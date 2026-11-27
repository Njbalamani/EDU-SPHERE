from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.permissions import IsAdmin, IsSelfOrAdmin, has_role
from .models import StudentProfile, TeacherProfile, User


class StudentProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = StudentProfile
        fields = ("student_id", "grade_level", "guardian_name", "interests", "learning_goal", "date_of_birth")


class TeacherProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = TeacherProfile
        fields = ("teacher_id", "department", "specialization", "qualifications", "years_experience")


class UserSerializer(serializers.ModelSerializer):
    student_profile = StudentProfileSerializer(read_only=True)
    teacher_profile = TeacherProfileSerializer(read_only=True)
    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = (
            "id", "email", "first_name", "last_name", "full_name", "role", "phone", "bio", "avatar",
            "is_verified", "date_joined", "student_profile", "teacher_profile",
        )
        read_only_fields = ("id", "date_joined", "role", "is_verified")


class AdminUserSerializer(UserSerializer):
    class Meta(UserSerializer.Meta):
        read_only_fields = ("id", "date_joined")

    def update(self, instance, validated_data):
        if "role" in validated_data:
            role = validated_data["role"]
            validated_data["is_staff"] = role == User.ROLE_ADMIN
            validated_data["is_superuser"] = role == User.ROLE_ADMIN
        return super().update(instance, validated_data)


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all().select_related("student_profile", "teacher_profile")
    serializer_class = UserSerializer

    def get_serializer_class(self):
        if has_role(self.request.user, "admin"):
            return AdminUserSerializer
        return UserSerializer

    def get_permissions(self):
        if self.action == "me":
            return [IsAuthenticated()]
        if self.action in {"update", "partial_update", "retrieve"}:
            return [IsSelfOrAdmin()]
        return [IsAdmin()]

    def get_queryset(self):
        if self.action == "me":
            return User.objects.filter(pk=self.request.user.pk)
        queryset = super().get_queryset()
        role = self.request.query_params.get("role")
        if role:
            queryset = queryset.filter(role=role)
        return queryset

    @action(detail=False, methods=["get", "patch"], permission_classes=[IsAuthenticated])
    def me(self, request):
        if request.method == "PATCH":
            serializer = self.get_serializer(request.user, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
            return Response(serializer.data)
        return Response(self.get_serializer(request.user).data)
