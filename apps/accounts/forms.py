from django import forms
from django.contrib.auth.forms import UserCreationForm, UserChangeForm

from .models import User

class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True, label="Adres E-mail")
    class Meta:
        model = User
        fields = ['username', 'display_name', 'first_name', 'last_name', 'email', 'password1', 'password2']
    
class ProfileEditForm(UserChangeForm):
    password = None # ukrycie pola hasła domyśl. formularza
    class Meta:
        model = User
        fields = ['display_name', 'first_name', 'last_name', 'avatar', 'bio', 'profile_visibility'] #TODO: add email
