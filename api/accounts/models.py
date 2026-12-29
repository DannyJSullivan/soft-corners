from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from django.core.validators import MinLengthValidator, RegexValidator
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower, Upper

# No @, so a username can never be mistaken for someone else's email when signing in.
USERNAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]*$"


class Role(models.TextChoices):
    MEMBER = "member"
    ADMIN = "admin"


class Theme(models.TextChoices):
    DARK = "dark"
    LIGHT = "light"
    DEVICE = "device"  # whichever of the two the computer or phone is set to


# The preference that says whether grading fees are part of what a card cost. They are, until a user says no.
COUNT_GRADING_FEES = "count_grading_fees"


class UserManager(BaseUserManager):
    """What Django's createsuperuser command calls. Everyone else signs up through allauth."""

    def create_user(self, username, email, password=None, **fields):
        user = self.model(username=username, email=email.lower(), **fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, username, email, password=None, **fields):
        return self.create_user(username, email, password, role=Role.ADMIN, **fields)


class User(AbstractBaseUser):
    username = models.CharField(
        max_length=30,
        unique=True,
        validators=[
            MinLengthValidator(3),
            RegexValidator(
                USERNAME_PATTERN,
                "Use letters, numbers, dots, dashes and underscores, starting with a letter or number.",
            ),
        ],
    )
    email = models.EmailField(unique=True)
    role = models.CharField(choices=Role, default=Role.MEMBER)
    is_active = models.BooleanField(default=True)
    currency = models.CharField(max_length=3, default="USD")
    # Theme, whether grading fees count in cost, and the columns picked for desktop and phone.
    preferences = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = ["email"]

    class Meta:
        db_table = "app_user"
        constraints = [
            # Upper, because that is what Django's iexact lookup compares.
            models.UniqueConstraint(Upper("username"), name="app_user_username_any_case"),
            models.CheckConstraint(
                condition=Q(username__regex=USERNAME_PATTERN), name="app_user_username_check"
            ),
            models.CheckConstraint(condition=Q(email=Lower(F("email"))), name="app_user_email_lowercase"),
            models.CheckConstraint(condition=Q(role__in=Role.values), name="app_user_role_check"),
        ]

    # Django's admin asks these questions. The role is the only thing that answers them.
    @property
    def is_staff(self):
        return self.is_active and self.role == Role.ADMIN

    @property
    def is_superuser(self):
        return self.is_staff

    def has_perm(self, perm, obj=None):
        return self.is_staff

    def has_perms(self, perm_list, obj=None):
        return self.is_staff

    def has_module_perms(self, app_label):
        return self.is_staff
