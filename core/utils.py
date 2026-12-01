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
    Render the full KNOVA 2027 Digital ID Card as a high-res PNG matching digital_badge.html.
    Falls back to raw qr_bytes if Pillow rendering fails.
    """
    try:
        import io
        from PIL import Image, ImageDraw

        W = 660
        blue = (23, 104, 255)
        dark = (15, 23, 42)
        slate_700 = (51, 65, 85)
        slate_600 = (75, 85, 99)
        slate_500 = (100, 116, 139)
        slate_400 = (148, 163, 184)
        slate_300 = (203, 213, 225)
        slate_200 = (226, 232, 240)
        slate_50 = (248, 250, 252)

        f_top = _load_badge_font(26, bold=True)
        f_brand = _load_badge_font(70, bold=True)
        f_name = _load_badge_font(42, bold=True)
        f_sub = _load_badge_font(26, bold=False)
        f_role = _load_badge_font(36, bold=True)
        f_id_lbl = _load_badge_font(20, bold=True, mono=True)
        f_id_val = _load_badge_font(22, bold=True, mono=True)

        # Measure dynamic text lines first
        tmp_img = Image.new("RGB", (W, 200), (255, 255, 255))
        tmp_draw = ImageDraw.Draw(tmp_img)

        name_lines = _wrap_text(tmp_draw, registration.full_name or "KNOVA Attendee", f_name, W - 96)
        subtitle_text = getattr(registration, "current_education", "") or registration.role or "KNOVA Attendee"
        sub_lines = _wrap_text(tmp_draw, subtitle_text, f_sub, W - 120)

        lanyard_h = 52
        banner_h = 84
        wave_h = 128
        name_block_h = len(name_lines) * 52
        sub_block_h = len(sub_lines) * 36
        body_h = 46 + 150 + 34 + name_block_h + 12 + sub_block_h + 34 + 350 + 32 + 44 + 16 + 56 + 24
        H = lanyard_h + banner_h + body_h + wave_h

        img = Image.new("RGB", (W, H), (255, 255, 255))
        draw = ImageDraw.Draw(img)

        # 1. Lanyard slot header
        draw.rectangle([0, 0, W, lanyard_h], fill=slate_50)
        for x in range(0, W, 16):
            draw.line([(x, lanyard_h - 1), (min(x + 9, W), lanyard_h - 1)], fill=slate_300, width=2)
        hole_w, hole_h = 100, 18
        hx0 = (W - hole_w) // 2
        hy0 = (lanyard_h - hole_h) // 2
        draw.rounded_rectangle([hx0, hy0, hx0 + hole_w, hy0 + hole_h], radius=9, fill=slate_200, outline=slate_400, width=2)

        # 2. Top blue banner ("DIGITAL BADGE")
        y = lanyard_h
        draw.rectangle([0, y, W, y + banner_h], fill=blue)
        banner_text = "DIGITAL BADGE"
        tb = draw.textbbox((0, 0), banner_text, font=f_top)
        draw.text(((W - (tb[2] - tb[0])) // 2, y + (banner_h - (tb[3] - tb[1])) // 2 - 2), banner_text, fill=(255, 255, 255), font=f_top)
        y += banner_h + 46

        # 3. Brand: Knova / 2027
        for word, color in [("Knova", slate_600), ("2027", blue)]:
            wb = draw.textbbox((0, 0), word, font=f_brand)
            draw.text(((W - (wb[2] - wb[0])) // 2, y), word, fill=color, font=f_brand)
            y += 74
        y += 34

        # 4. Candidate Name
        for line in name_lines:
            lb = draw.textbbox((0, 0), line, font=f_name)
            draw.text(((W - (lb[2] - lb[0])) // 2, y), line, fill=dark, font=f_name)
            y += 52
        y += 10

        # 5. Subtitle
        for line in sub_lines:
            lb = draw.textbbox((0, 0), line, font=f_sub)
            draw.text(((W - (lb[2] - lb[0])) // 2, y), line, fill=slate_700, font=f_sub)
            y += 36
        y += 34

        # 6. QR Code
        qr_img = Image.open(io.BytesIO(qr_bytes)).convert("RGB")
        qr_size = 350
        qr_img = qr_img.resize((qr_size, qr_size), Image.NEAREST)
        img.paste(qr_img, ((W - qr_size) // 2, y))
        y += qr_size + 32

        # 7. Role
        role_upper = (registration.role or "VISITOR").upper()
        rb = draw.textbbox((0, 0), role_upper, font=f_role)
        draw.text(((W - (rb[2] - rb[0])) // 2, y), role_upper, fill=dark, font=f_role)
        y += 50

        # 8. ID Pill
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
        pill_h = 48
        px0 = (W - pill_w) // 2
        draw.rounded_rectangle([px0, y, px0 + pill_w, y + pill_h], radius=24, fill=(241, 245, 249), outline=slate_200, width=2)
        draw.text((px0 + 24, y + 13), id_label, fill=slate_500, font=f_id_lbl)
        draw.text((px0 + 24 + w1 + 14, y + 12), badge_id, fill=dark, font=f_id_val)

        # 9. Bottom waves (scaled from SVG viewBox 350x75)
        wy0 = H - wave_h
        sx = W / 350.0
        sy = wave_h / 75.0

        def _pt(vx, vy):
            return (vx * sx, wy0 + vy * sy)

        left_wave = (
            [_pt(0, 42)]
            + _cubic_bezier_points(_pt(0, 42), _pt(20, 32), _pt(50, 34), _pt(82, 52))
            + _cubic_bezier_points(_pt(82, 52), _pt(102, 63), _pt(118, 72), _pt(126, 75))
            + [_pt(0, 75)]
        )
        draw.polygon(left_wave, fill=blue)

        right_wave = (
            [_pt(142, 75)]
            + _cubic_bezier_points(_pt(142, 75), _pt(175, 72), _pt(215, 58), _pt(255, 50))
            + _cubic_bezier_points(_pt(255, 50), _pt(295, 42), _pt(328, 30), _pt(350, 24))
            + [_pt(350, 75)]
        )
        draw.polygon(right_wave, fill=blue)

        # Crisp outer border
        draw.rectangle([0, 0, W - 1, H - 1], outline=slate_200, width=2)

        out = io.BytesIO()
        img.save(out, format="PNG")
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
