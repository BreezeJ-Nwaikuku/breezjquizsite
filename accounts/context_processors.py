def role_context(request):
    user = request.user
    if not user.is_authenticated:
        return {
            "is_student": False,
            "is_teacher": False,
            "is_administrator": False,
        }
    return {
        "is_student": user.is_student,
        "is_teacher": user.is_teacher,
        "is_administrator": user.is_admin,
    }