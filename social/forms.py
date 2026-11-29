from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from social.models import Comment, Post, Profile

User = get_user_model()


class RegistrationForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email


class PostForm(forms.ModelForm):
    body = forms.CharField(
        max_length=2000,
        required=False,
        widget=forms.Textarea(
            attrs={
                "rows": 4,
                "maxlength": 2000,
                "placeholder": "What's on your mind?",
            }
        ),
    )
    class Meta:
        model = Post
        fields = ("body", "image")
        widgets = {
            "image": forms.ClearableFileInput(
                attrs={
                    "accept": ".jpg,.jpeg,.png,.webp",
                    "class": "image-input",
                }
            )
        }

    def clean_body(self):
        body = self.cleaned_data["body"].strip()
        return body

    def clean_image(self):
        image = self.cleaned_data.get("image")
        if image and image.size > 8 * 1024 * 1024:
            raise forms.ValidationError("Post images must be 8 MB or smaller.")
        return image

    def clean(self):
        cleaned_data = super().clean()
        if not cleaned_data.get("body") and not cleaned_data.get("image"):
            raise forms.ValidationError("Add some text or choose an image for your post.")
        return cleaned_data


class CommentForm(forms.ModelForm):
    body = forms.CharField(
        max_length=500,
        error_messages={"required": "A comment can't be empty."},
        widget=forms.TextInput(
            attrs={"maxlength": 500, "placeholder": "Write a comment..."}
        ),
    )

    class Meta:
        model = Comment
        fields = ("body",)

    def clean_body(self):
        body = self.cleaned_data["body"].strip()
        if not body:
            raise forms.ValidationError("A comment can't be empty.")
        return body


class ProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ("bio", "picture")
        widgets = {
            "bio": forms.Textarea(
                attrs={
                    "rows": 3,
                    "maxlength": 280,
                    "placeholder": "A little about you...",
                }
            )
        }

    def clean_picture(self):
        picture = self.cleaned_data.get("picture")
        if picture and picture.size > 5 * 1024 * 1024:
            raise forms.ValidationError("Profile images must be 5 MB or smaller.")
        return picture
