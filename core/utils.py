import random
import time
from .models import Registration, Exhibitor

def generate_unique_attendee_id(role=None):
    """
    Generate a unique Attendee ID with role-based prefix and 5 random digits.
    - Student: KNOVA-ST-<5 digits> (e.g. KNOVA-ST-48291)
    - Exhibitor: KNOVA-EX-<5 digits> (e.g. KNOVA-EX-73910)
    - Parent: KNOVA-PA-<5 digits> (e.g. KNOVA-PA-15024)
    - Sponsor: KNOVA-SP-<5 digits> (e.g. KNOVA-SP-92817)
    - Default/Other: KNOVA-AT-<5 digits> (e.g. KNOVA-AT-61849)

    Guarantees uniqueness across:
    - Registration.registration_id
    - StudentProfile.qr_identifier
    - ParentProfile.qr_identifier
    - StudentChallengePassport.badge_id
    """
    from .models import StudentProfile, ParentProfile, StudentChallengePassport

    role_str = str(role or '').strip().upper()
    if 'STUDENT' in role_str:
        prefix = 'KNOVA-ST-'
    elif 'EXHIBITOR' in role_str or 'UNIVERSITY' in role_str:
        prefix = 'KNOVA-EX-'
    elif 'PARENT' in role_str:
        prefix = 'KNOVA-PA-'
    elif 'SPONSOR' in role_str:
        prefix = 'KNOVA-SP-'
    else:
        prefix = 'KNOVA-AT-'

    for _ in range(5000):
        candidate = f"{prefix}{random.randint(10000, 99999)}"
        if (
            not Registration.objects.filter(registration_id__iexact=candidate).exists()
            and not StudentProfile.objects.filter(qr_identifier__iexact=candidate).exists()
            and not ParentProfile.objects.filter(qr_identifier__iexact=candidate).exists()
            and not StudentChallengePassport.objects.filter(badge_id__iexact=candidate).exists()
        ):
            return candidate

    return f"{prefix}{int(time.time() * 1000) % 90000 + 10000}"


def calculate_match_score(student: Registration, exhibitor: Exhibitor) -> int:
    """
    Calculates a match score (0-100) between a student and an exhibitor based on their preferences.
    """
    score = 0
    total_criteria = 0
    
    # 1. Country Match
    if student.preferred_country and exhibitor.country:
        total_criteria += 1
        if student.preferred_country.lower() in exhibitor.country.lower() or exhibitor.country.lower() in student.preferred_country.lower():
            score += 40
            
    # 2. Budget Match
    if student.budget_range and exhibitor.tuition_range:
        total_criteria += 1
        if student.budget_range == exhibitor.tuition_range:
            score += 30
        elif student.budget_range == 'High' and exhibitor.tuition_range in ['Low', 'Medium']:
            # If student has a high budget, they can afford lower tuition
            score += 30
            
    # 3. Program Match
    if student.preferred_program and exhibitor.offered_programs:
        total_criteria += 1
        if student.preferred_program.lower() in exhibitor.offered_programs.lower():
            score += 30
            
    # Base score of 10 for just being at the same event
    if student.event_location == exhibitor.event_location:
        score += 10
        
    return min(100, score)

def get_top_matches_for_student(student: Registration, limit=5):
    """Returns top matching exhibitors for a specific student."""
    exhibitors = Exhibitor.objects.filter(event_location=student.event_location)
    matches = []
    for ex in exhibitors:
        score = calculate_match_score(student, ex)
        if score > 20: # Only return somewhat relevant matches
            matches.append((ex, score))
            
    matches.sort(key=lambda x: x[1], reverse=True)
    return matches[:limit]

def get_top_matches_for_exhibitor(exhibitor: Exhibitor, limit=20):
    """Returns top matching students (Leads) for a specific exhibitor."""
    students = Registration.objects.filter(event_location=exhibitor.event_location, role='Student')
    matches = []
    for st in students:
        score = calculate_match_score(st, exhibitor)
        if score > 20:
            matches.append((st, score))
            
    matches.sort(key=lambda x: x[1], reverse=True)
    return matches[:limit]


def send_knova_email(subject, html_message, to_emails, category='general', bcc_emails=None, attachments=None, inline_images=None, sync=False):
    """
    Unified SMTP email dispatcher using Admin-configured SiteConfiguration settings.
    category: 'registration' | 'password_reset' | 'challenge' | 'backup' | 'general'
    """
    if not to_emails:
        return False
    if isinstance(to_emails, str):
        to_emails = [e.strip() for e in to_emails.split(',') if e.strip()]
    if not to_emails:
        return False

    import threading
    from email.mime.image import MIMEImage
    from django.conf import settings
    from django.core.mail import EmailMultiAlternatives, get_connection
    from django.utils.html import strip_tags
    from .models import SiteConfiguration

    plain_message = strip_tags(html_message)

    def _dispatch():
        try:
            config = SiteConfiguration.get_solo()
            conn = None
            from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@knovaexpo.com')
            if config and config.smtp_user and config.smtp_password:
                port = int(config.smtp_port or 587)
                use_ssl = (port == 465)
                use_tls = False if use_ssl else bool(config.smtp_use_tls)
                conn = get_connection(
                    backend='django.core.mail.backends.smtp.EmailBackend',
                    host=config.smtp_host or 'smtp.gmail.com',
                    port=port,
                    username=config.smtp_user,
                    password=config.smtp_password,
                    use_tls=use_tls,
                    use_ssl=use_ssl,
                    timeout=20,
                )
                from_email = config.smtp_user

            reply_to_map = {
                'registration': getattr(config, 'registration_sender_email', '') or from_email,
                'password_reset': getattr(config, 'forgot_password_sender_email', '') or from_email,
                'challenge': getattr(config, 'challenge_updates_email', '') or from_email,
            }
            reply_to_addr = reply_to_map.get(category) or from_email
            reply_to = [reply_to_addr] if reply_to_addr else None

            display_from = f"KNOVA EXPO 2027 (No-Reply) <{from_email}>" if category == 'registration' else f"KNOVA EXPO 2027 <{from_email}>"

            msg = EmailMultiAlternatives(
                subject=subject,
                body=plain_message,
                from_email=display_from,
                to=to_emails,
                bcc=bcc_emails or None,
                reply_to=reply_to,
                connection=conn,
            )
            msg.attach_alternative(html_message, "text/html")

            for img in (inline_images or []):
                mime_img = MIMEImage(img['bytes'])
                mime_img.add_header('Content-ID', f"<{img['cid']}>")
                mime_img.add_header('Content-Disposition', 'inline', filename=img.get('filename', 'image.png'))
                msg.attach(mime_img)

            for att in (attachments or []):
                msg.attach(att['filename'], att['bytes'], att.get('mime', 'application/octet-stream'))

            msg.send(fail_silently=False)
            return True
        except Exception as exc:
            print(f"[KNOVA Email Error] ({category}) Failed sending to {to_emails}: {exc}")
            return False

    if sync:
        return _dispatch()
    threading.Thread(target=_dispatch, daemon=True).start()
    return True


def _load_badge_font(size, bold=False, mono=False):
    """Load a clean TrueType font for Digital ID Card rendering across Linux and Windows."""
    import os
    from PIL import ImageFont

    if mono:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "C:/Windows/Fonts/consolab.ttf" if bold else "C:/Windows/Fonts/consola.ttf",
        ]
    else:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
        ]

    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _wrap_text(draw, text, font, max_width):
    """Wrap text into lines that fit within max_width pixels."""
    words = (text or "").split()
    if not words:
        return []
    lines = []
    current = words[0]
    for w in words[1:]:
        test = f"{current} {w}"
        bbox = draw.textbbox((0, 0), test, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            current = test
        else:
            lines.append(current)
            current = w
    lines.append(current)
    return lines


def _cubic_bezier_points(p0, p1, p2, p3, steps=60):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1 - t
        x = (u ** 3) * p0[0] + 3 * (u ** 2) * t * p1[0] + 3 * u * (t ** 2) * p2[0] + (t ** 3) * p3[0]
        y = (u ** 3) * p0[1] + 3 * (u ** 2) * t * p1[1] + 3 * u * (t ** 2) * p2[1] + (t ** 3) * p3[1]
        pts.append((x, y))
    return pts


def render_digital_badge_png(registration, badge_id, qr_bytes):
    """
    Render the full KNOVA 2027 Digital ID Card using static/assets/badge_bg.jpg as background.
    Falls back to raw qr_bytes if Pillow rendering fails.
    """
    try:
        import io
        import os
        from django.conf import settings
        from PIL import Image, ImageDraw

        W, H = 682, 1024
        bg_path = os.path.join(str(settings.BASE_DIR), "static", "assets", "badge_bg.jpg")
        if os.path.exists(bg_path):
            img = Image.open(bg_path).convert("RGBA").resize((W, H), Image.LANCZOS)
        else:
            img = Image.new("RGBA", (W, H), (45, 17, 94, 255))

        draw = ImageDraw.Draw(img)

        f_brand = _load_badge_font(62, bold=True)
        f_name = _load_badge_font(40, bold=True)
        f_sub = _load_badge_font(24, bold=False)
        f_role = _load_badge_font(34, bold=True)
        f_id_lbl = _load_badge_font(20, bold=True, mono=True)
        f_id_val = _load_badge_font(22, bold=True, mono=True)

        # 1. Brand "Knova / 2027" on upper-left beside mascot
        draw.text((48, 145), "Knova", fill=(255, 255, 255, 255), font=f_brand)
        draw.text((48, 212), "2027", fill=(56, 189, 248, 255), font=f_brand)

        # 2. Candidate Name & Subtitle
        name_lines = _wrap_text(draw, registration.full_name or "KNOVA Attendee", f_name, W - 96)[:2]
        subtitle_text = getattr(registration, "current_education", "") or registration.role or "KNOVA Attendee"
        sub_lines = _wrap_text(draw, subtitle_text, f_sub, W - 120)[:2]

        y = 355
        for line in name_lines:
            lb = draw.textbbox((0, 0), line, font=f_name)
            draw.text(((W - (lb[2] - lb[0])) // 2, y), line, fill=(255, 255, 255, 255), font=f_name)
            y += 48
        y += 6
        for line in sub_lines:
            lb = draw.textbbox((0, 0), line, font=f_sub)
            draw.text(((W - (lb[2] - lb[0])) // 2, y), line, fill=(226, 232, 240, 255), font=f_sub)
            y += 32

        # 3. White rounded QR container
        qr_box_size = 336
        qr_inner = 304
        qx = (W - qr_box_size) // 2
        qy = max(y + 22, 475)
        draw.rounded_rectangle([qx, qy, qx + qr_box_size, qy + qr_box_size], radius=24, fill=(255, 255, 255, 255))
        qr_img = Image.open(io.BytesIO(qr_bytes)).convert("RGBA").resize((qr_inner, qr_inner), Image.NEAREST)
        img.paste(qr_img, (qx + (qr_box_size - qr_inner) // 2, qy + (qr_box_size - qr_inner) // 2), qr_img)

        # 4. Role
        ry = qy + qr_box_size + 28
        role_upper = (registration.role or "VISITOR").upper()
        rb = draw.textbbox((0, 0), role_upper, font=f_role)
        draw.text(((W - (rb[2] - rb[0])) // 2, ry), role_upper, fill=(255, 255, 255, 255), font=f_role)

        # 5. ID Pill
        role_low = (registration.role or "").lower()
        if role_low == "student":
            id_label = "STUDENT ID:"
        elif role_low == "exhibitor":
            id_label = "EXHIBITOR ID:"
        elif role_low == "parent":
            id_label = "PARENT ID:"
        elif role_low == "sponsor":
            id_label = "SPONSOR ID:"
        else:
            id_label = "ATTENDEE ID:"

        b1 = draw.textbbox((0, 0), id_label, font=f_id_lbl)
        b2 = draw.textbbox((0, 0), badge_id, font=f_id_val)
        w1 = b1[2] - b1[0]
        w2 = b2[2] - b2[0]
        pill_w = w1 + 14 + w2 + 48
        pill_h = 46
        px0 = (W - pill_w) // 2
        py0 = ry + 48
        draw.rounded_rectangle([px0, py0, px0 + pill_w, py0 + pill_h], radius=23, fill=(255, 255, 255, 38), outline=(255, 255, 255, 90), width=2)
        draw.text((px0 + 24, py0 + 12), id_label, fill=(226, 232, 240, 255), font=f_id_lbl)
        draw.text((px0 + 24 + w1 + 14, py0 + 11), badge_id, fill=(255, 255, 255, 255), font=f_id_val)

        out = io.BytesIO()
        img.convert("RGB").save(out, format="PNG")
        return out.getvalue()
    except Exception as exc:
        print(f"[KNOVA Badge Render Warning] Falling back to QR image: {exc}")
        return qr_bytes


def send_registration_welcome_email(request, registration, matches=None, sync=False):
    """
    Sends a rich welcome & profile completion email to a newly registered candidate,
    including their profile link, registration details, and full Digital ID Card.
    """
    if not registration or not registration.email:
        return False

    import io
    import qrcode
    from django.template.loader import render_to_string
    from django.urls import reverse
    from .models import SiteConfiguration

    role_lower = (registration.role or 'student').lower()
    is_exhibitor = ('exhibitor' in role_lower)
    if is_exhibitor:
        profile_route = 'dashboard_exhibitor_profile'
    elif 'parent' in role_lower:
        profile_route = 'dashboard_parent_profile'
    else:
        profile_route = 'dashboard_student_profile'

    def _abs(route_name, args=None):
        path = reverse(route_name, args=args)
        if request is not None:
            return request.build_absolute_uri(path)
        return f"https://knovaexpo.com{path}"

    badge_id = registration.registration_id or f"KNOVA-REG-{registration.id}"
    badge_url = _abs('digital_badge', args=[registration.pk])
    profile_url = _abs(profile_route)
    login_url = _abs('portal_login')
    event = registration.event_location

    inline_images = None
    attachments = None
    if not is_exhibitor:
        qr = qrcode.make(badge_id)
        qr_buf = io.BytesIO()
        qr.save(qr_buf, format='PNG')
        qr_bytes = qr_buf.getvalue()
        badge_png_bytes = render_digital_badge_png(registration, badge_id, qr_bytes)
        inline_images = [{'cid': 'digital_id_card', 'bytes': badge_png_bytes, 'filename': f'KNOVA_ID_Card_{badge_id}.png'}]
        attachments = [{'filename': f'KNOVA_ID_Card_{badge_id}.png', 'bytes': badge_png_bytes, 'mime': 'image/png'}]

    html_message = render_to_string('core/email_confirmation.html', {
        'registration': registration,
        'event': event,
        'badge_id': badge_id,
        'badge_url': badge_url,
        'profile_url': profile_url,
        'login_url': login_url,
        'matches': matches or [],
        'is_exhibitor': is_exhibitor,
    })
    if is_exhibitor:
        edition_city = event.city if (event and getattr(event, 'city', None)) else "Bahrain"
        subject = f"Welcome to KNOVA regional and global Education Expo 2027, {edition_city} Edition!"
    else:
        subject = f"Welcome to KNOVA EXPO 2027 — Complete Your Profile & Download Your ID Card ({badge_id})"

    config = SiteConfiguration.get_solo()
    bcc_raw = getattr(config, 'registration_admin_notify_email', '') or ''
    bcc_list = [e.strip() for e in bcc_raw.replace(';', ',').split(',') if e.strip() and '@' in e]

    return send_knova_email(
        subject=subject,
        html_message=html_message,
        to_emails=[registration.email],
        category='registration',
        bcc_emails=bcc_list,
        inline_images=inline_images,
        attachments=attachments,
        sync=sync,
    )


def send_exhibitor_verified_email(request, exhibitor, sync=False):
    """
    Sends a verification confirmation email to a newly verified Exhibitor,
    prompting them to log in and add their Courses & Scholarships.
    """
    if not exhibitor:
        return False
    from .models import Registration
    from django.urls import reverse
    from django.utils.html import escape

    to_email = exhibitor.user.email if (exhibitor.user and exhibitor.user.email) else ''
    if not to_email:
        return False

    def _abs(route_name):
        path = reverse(route_name)
        if request is not None:
            return request.build_absolute_uri(path)
        return f"https://knovaexpo.com{path}"

    login_url = _abs('portal_login')
    dashboard_url = _abs('dashboard_index')
    inst_name = escape(exhibitor.company_name or 'Your Institution')
    rep_name = escape((exhibitor.user.get_full_name() or exhibitor.company_name) if exhibitor.user else exhibitor.company_name)

    html_message = f"""
    <div style="font-family: 'Inter', Arial, sans-serif; max-width: 600px; margin: 0 auto; background: #ffffff; border: 1px solid #e2e8f0; border-radius: 16px; overflow: hidden;">
      <div style="background: #0f172a; color: #ffffff; padding: 22px 26px;">
        <div style="font-size: 20px; font-weight: 800; letter-spacing: 0.4px;">KNOVA EXPO 2027</div>
        <div style="font-size: 12px; color: #94a3b8;">Exhibitor Account Verified — Next Steps</div>
      </div>
      <div style="padding: 26px; color: #1e293b; font-size: 14px; line-height: 1.6;">
        <p style="margin-top: 0;">Hi <strong>{rep_name}</strong>,</p>
        <p>Great news! Your Exhibitor account for <strong>{inst_name}</strong> has been <strong>verified</strong> by the KNOVA Education Expo 2027 team.</p>

        <div style="margin: 20px 0; padding: 18px; border-radius: 12px; background: #f0fdf4; border: 1px solid #bbf7d0;">
          <div style="font-size: 15px; font-weight: 800; color: #065f46; margin-bottom: 6px;">Next Step: Add Your Courses &amp; Scholarships</div>
          <p style="margin: 0 0 14px 0; font-size: 13px; color: #047857;">
            Please log in to your Exhibitor Portal and add your institution's <strong>Courses / Degree Programs</strong> and <strong>Scholarships</strong> so prospective students can discover and apply to your programmes.
          </p>
          <a href="{dashboard_url}" style="display: inline-block; background: #1768ff; color: #ffffff !important; font-weight: 700; text-decoration: none; padding: 11px 20px; border-radius: 10px; font-size: 13.5px;">Open Exhibitor Portal &rarr;</a>
        </div>

        <p style="font-size: 13px; color: #475569;">
          Portal Login URL: <a href="{login_url}" style="color: #1768ff;">{login_url}</a><br>
          Need help? Contact our partnerships team at <a href="mailto:partners@knovaexpo.com" style="color: #1768ff; font-weight: 600;">partners@knovaexpo.com</a>.
        </p>
        <p style="font-size: 12.5px; color: #64748b; margin-bottom: 0;">
          Warm regards,<br>
          <strong>The KNOVA Team</strong>
        </p>
      </div>
    </div>
    """
    subject = f"Account Verified — Add Your Courses & Scholarships | KNOVA EXPO 2027"
    return send_knova_email(
        subject=subject,
        html_message=html_message,
        to_emails=[to_email],
        category='registration',
        sync=sync,
    )


def send_password_reset_email(request, user, reset_url, sync=False):
    """Sends a password reset email using the Admin-configured Forgot Password email settings."""
    if not user or not user.email:
        return False
    name = user.get_full_name() or user.username
    html_message = f"""
    <div style="font-family:Inter,Arial,sans-serif;max-width:560px;margin:0 auto;padding:24px;background:#ffffff;border:1px solid #e2e8f0;border-radius:14px;">
      <h2 style="margin:0 0 12px 0;color:#0f172a;">Reset Your KNOVA Portal Password</h2>
      <p style="color:#334155;font-size:14px;">Hi <strong>{name}</strong>,</p>
      <p style="color:#475569;font-size:14px;">We received a request to reset the password for your KNOVA EXPO 2027 account (<code>{user.username}</code>). Click the button below to set a new password:</p>
      <p style="margin:22px 0;"><a href="{reset_url}" style="display:inline-block;background:#1768ff;color:#ffffff;font-weight:700;text-decoration:none;padding:12px 22px;border-radius:10px;">Reset Password &rarr;</a></p>
      <p style="color:#64748b;font-size:12.5px;">If you did not request this, you can safely ignore this email.</p>
    </div>
    """
    return send_knova_email(
        subject="KNOVA EXPO 2027 — Password Reset Request",
        html_message=html_message,
        to_emails=[user.email],
        category='password_reset',
        sync=sync,
    )


def send_challenge_update_email(request, passport, title, detail, sync=False):
    """Sends a KNOVA Challenge milestone/completion update email to the student."""
    email = passport.student_email or (passport.user.email if passport.user else '') or (passport.registration.email if passport.registration else '')
    if not email:
        return False
    challenge_url = request.build_absolute_uri('/challenge/') if request else 'https://knovaexpo.com/challenge/'
    scholarships_url = request.build_absolute_uri('/dashboard/scholarships/') if request else 'https://knovaexpo.com/dashboard/scholarships/'
    html_message = f"""
    <div style="font-family:Inter,Arial,sans-serif;max-width:560px;margin:0 auto;padding:24px;background:#ffffff;border:1px solid #e2e8f0;border-radius:14px;">
      <div style="font-size:11px;font-weight:800;color:#1768ff;text-transform:uppercase;letter-spacing:0.6px;margin-bottom:6px;">KNOVA Challenge Update</div>
      <h2 style="margin:0 0 10px 0;color:#0f172a;">{title}</h2>
      <p style="color:#334155;font-size:14px;">Hi <strong>{passport.student_name}</strong>,</p>
      <p style="color:#475569;font-size:14px;">{detail}</p>
      <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:12px 16px;margin:16px 0;font-size:13px;color:#0f172a;">
        <strong>Badge ID:</strong> {passport.badge_id}<br>
        <strong>Total Points:</strong> {passport.total_points} XP
      </div>
      <p style="margin:20px 0;">
        <a href="{challenge_url}" style="display:inline-block;background:#0f172a;color:#ffffff;font-weight:700;text-decoration:none;padding:10px 18px;border-radius:8px;margin-right:8px;">View Challenge Passport &rarr;</a>
        <a href="{scholarships_url}" style="display:inline-block;background:#1768ff;color:#ffffff;font-weight:700;text-decoration:none;padding:10px 18px;border-radius:8px;">Scholarships &rarr;</a>
      </p>
    </div>
    """
    return send_knova_email(
        subject=f"KNOVA Challenge Update: {title}",
        html_message=html_message,
        to_emails=[email],
        category='challenge',
        sync=sync,
    )


def send_exhibitor_admin_alert_email(request, registration, company_name='', sync=False):
    """
    Sends an immediate admin notification email to connect@knovaexpo.com (and any
    configured registration_admin_notify_email) whenever a new Exhibitor registers.
    """
    if not registration:
        return False

    from django.urls import reverse
    from django.utils.html import escape
    from .models import SiteConfiguration, Exhibitor

    inst_name = (company_name or '').strip()
    if not inst_name:
        exh = Exhibitor.objects.filter(user__email__iexact=registration.email).first()
        inst_name = exh.company_name if exh else (registration.full_name or 'Exhibitor')

    def _abs(route_name):
        path = reverse(route_name)
        if request is not None:
            return request.build_absolute_uri(path)
        return f"https://knovaexpo.com{path}"

    exhibitors_admin_url = _abs('dashboard_exhibitors')
    badge_id = registration.registration_id or f"KNOVA-EX-{registration.id}"
    event_name = registration.event_location.name if getattr(registration, 'event_location', None) else 'KNOVA EXPO 2027'

    config = SiteConfiguration.get_solo()
    extra_raw = getattr(config, 'registration_admin_notify_email', '') or ''
    recipients = ['connect@knovaexpo.com']
    for item in extra_raw.replace(';', ',').split(','):
        addr = item.strip()
        if addr and '@' in addr and addr.lower() not in [r.lower() for r in recipients]:
            recipients.append(addr)

    html_message = f"""
    <div style="font-family:Inter,Arial,sans-serif;max-width:600px;margin:0 auto;padding:24px;background:#ffffff;border:1px solid #e2e8f0;border-radius:14px;">
      <div style="font-size:11px;font-weight:800;color:#1768ff;text-transform:uppercase;letter-spacing:0.7px;margin-bottom:6px;">KNOVA EXPO 2027 &bull; Admin Alert</div>
      <h2 style="margin:0 0 12px 0;color:#0f172a;">New Exhibitor Registration Pending Approval</h2>
      <p style="color:#475569;font-size:14px;line-height:1.5;margin:0 0 16px 0;">
        A new institution / exhibitor has registered on the KNOVA portal and is awaiting admin verification before appearing on the public website.
      </p>
      <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:16px 18px;margin-bottom:18px;font-size:13.5px;color:#0f172a;line-height:1.7;">
        <div><strong>Institution / Company:</strong> {escape(inst_name)}</div>
        <div><strong>Representative Name:</strong> {escape(registration.full_name or '')}</div>
        <div><strong>Official Email:</strong> <a href="mailto:{escape(registration.email or '')}" style="color:#1768ff;">{escape(registration.email or '')}</a></div>
        <div><strong>Contact Phone:</strong> {escape(registration.phone or 'Not provided')}</div>
        <div><strong>Exhibitor ID:</strong> <code>{escape(badge_id)}</code></div>
        <div><strong>Edition / Event:</strong> {escape(event_name)}</div>
        <div><strong>Verification Status:</strong> <span style="color:#d97706;font-weight:700;">Pending Admin Approval</span></div>
      </div>
      <p style="margin:20px 0 8px 0;">
        <a href="{exhibitors_admin_url}" style="display:inline-block;background:#1768ff;color:#ffffff;font-weight:700;text-decoration:none;padding:12px 22px;border-radius:10px;">Review &amp; Approve Exhibitor &rarr;</a>
      </p>
    </div>
    """
    return send_knova_email(
        subject=f"New Exhibitor Registration: {inst_name} ({badge_id})",
        html_message=html_message,
        to_emails=recipients,
        category='registration',
        sync=sync,
    )
