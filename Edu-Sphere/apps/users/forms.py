from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import StudentProfile, TeacherProfile, User


class StyledFormMixin:
    def apply_styles(self):
        for field in self.fields.values():
            css = field.widget.attrs.get("class", "")
            field.widget.attrs["class"] = f"{css} form-control".strip()
            field.widget.attrs.setdefault("placeholder", field.label)


class RegistrationForm(StyledFormMixin, UserCreationForm):
    role = forms.ChoiceField(
        choices=[(User.ROLE_STUDENT, "Student"), (User.ROLE_TEACHER, "Teacher")],
        label="I am joining as",
    )
    grade_level = forms.CharField(max_length=64, required=False, label="Grade / year level")
    department = forms.CharField(max_length=120, required=False, label="Department / specialization")

    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "role", "password1", "password2")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()
        self.fields["email"].widget.attrs["autocomplete"] = "email"

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = self.cleaned_data["role"]
        if commit:
            user.save()
            if user.role == User.ROLE_STUDENT:
                StudentProfile.objects.filter(user=user).update(grade_level=self.cleaned_data.get("grade_level", ""))
            else:
                TeacherProfile.objects.filter(user=user).update(department=self.cleaned_data.get("department", ""))
        return user


class LoginForm(StyledFormMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()
        self.fields["username"].label = "Email address"
        self.fields["username"].widget.attrs["autocomplete"] = "email"


class UserUpdateForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "phone", "bio", "avatar")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()


class StudentProfileForm(StyledFormMixin, forms.ModelForm):
    interests_text = forms.CharField(
        required=False,
        label="Interests (comma separated)",
        widget=forms.Textarea(attrs={"rows": 2}),
    )

    class Meta:
        model = StudentProfile
        fields = ("student_id", "date_of_birth", "grade_level", "guardian_name", "address", "learning_goal")
        widgets = {"date_of_birth": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()
        if self.instance and self.instance.pk:
            self.fields["interests_text"].initial = ", ".join(self.instance.interests or [])

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.interests = [
            item.strip() for item in self.cleaned_data.get("interests_text", "").split(",") if item.strip()
        ]
        if commit:
            instance.save()
        return instance


class TeacherProfileForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = TeacherProfile
        fields = ("teacher_id", "department", "specialization", "qualifications", "years_experience")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()
