from django import forms
from django.core.validators import MinValueValidator, MaxValueValidator
from .models import Review

class CreateReviewForm(forms.ModelForm):
    # game
    # user
    rating = forms.IntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    body = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}), max_length=300)
    # created_at
    class Meta:
        model = Review
        fields = ['rating', 'body']