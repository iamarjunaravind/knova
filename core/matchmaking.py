from .models import Course, University
from django.db.models import Q

def calculate_matches(student_profile):
    """
    Calculates match scores for Universities and Courses based on the StudentProfile.
    """
    courses = Course.objects.filter(is_active=True, status='Approved').filter(
        Q(university__isnull=True) | Q(university__is_approved=True)
    ).select_related('university', 'university__profile', 'category')

    student_budget = (student_profile.budget_range or '').strip()
    budget_map = {
        'Low': ['Under $10k', '$1,', '$2,', '$3,', '$4,', '$5,', '$6,', '$7,', '$8,', '$9,'],
        'Medium': ['Under $10k', '$10k-$30k', '$1', '$2'],
        'High': ['Under $10k', '$10k-$30k', 'Over $30k']
    }

    pref_country = (student_profile.preferred_country or '').strip()
    pref_program = (student_profile.preferred_program or '').strip()
    pref_degree = (student_profile.preferred_degree or '').strip().lower()

    degree_aliases = {
        'bachelors': ('bachelors', 'bachelor', 'undergraduate'),
        'undergraduate': ('bachelors', 'bachelor', 'undergraduate'),
        'masters': ('masters', 'master', 'postgraduate'),
        'postgraduate': ('masters', 'master', 'postgraduate'),
    }

    matched_courses = []
    for course in courses:
        score = 0
        reasons = []

        # 1. Budget Matching
        if student_budget and student_budget in budget_map and course.fees:
            if any(b_level.lower() in course.fees.lower() for b_level in budget_map[student_budget]):
                score += 20
                reasons.append("Matches your budget")

        # 2. Country Matching
        if pref_country:
            preferred_countries = [c.strip().lower() for c in pref_country.split(',') if c.strip()]
            uni_prof = getattr(course.university, 'profile', None) if course.university else None
            uni_loc = f"{getattr(uni_prof, 'location_state_country', '')} {getattr(uni_prof, 'location_city', '')}".lower()
            if preferred_countries and any(pc in uni_loc for pc in preferred_countries):
                score += 40
                reasons.append("In your preferred location")

        # 3. Program / Stream Matching
        if pref_program:
            preferred_programs = [p.strip().lower() for p in pref_program.split(',') if p.strip()]
            course_text = f"{course.name} {course.stream} {course.category.name if course.category else ''}".lower()
            if preferred_programs and any(pp in course_text for pp in preferred_programs):
                score += 30
                reasons.append("Matches your program of interest")

        # 4. Degree Level Matching (supports Bachelors <-> Undergraduate, Masters <-> Postgraduate)
        if pref_degree:
            c_deg = (course.degree_type or '').strip().lower()
            accepted = degree_aliases.get(pref_degree, (pref_degree,))
            if c_deg in accepted or any(a in c_deg for a in accepted):
                score += 25
                reasons.append("Matches your degree level")

        # Include all approved courses when searching broadly (e.g. All Destinations / no keyword filter)
        if score == 0 and not pref_country and not pref_program:
            score = 10
            reasons.append("Available Expo Program")

        if score > 0:
            matched_courses.append({
                'course': course,
                'score': score,
                'reasons': reasons
            })

    matched_courses.sort(key=lambda x: x['score'], reverse=True)
    return matched_courses[:20]
