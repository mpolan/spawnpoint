from django import forms

from .models import Post

class CreatePostForm(forms.ModelForm):
    body = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}), max_length=10000)
    class Meta:
        model = Post
        fields = ["game", "tags", "title", "body", "post_type"] 