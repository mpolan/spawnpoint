from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from .models import User

class RegisterForm(UserCreationForm):
    class Meta:
        model = User
        fields = ['username', 'email', 'password1', 'password2']
    
class ProfileEditForm(UserChangeForm):
    password = None # ukrycie pola hasła domyśl. formularza
    class Meta:
        model = User
        fields = ['username', 'email', 'avatar', 'bio']
