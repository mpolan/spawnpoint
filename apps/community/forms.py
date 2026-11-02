from django import forms
from django.forms import inlineformset_factory
from .models import Post, Comment, PostMedia

class CreatePostForm(forms.ModelForm):
    body = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}), max_length=10000)
    class Meta:
        model = Post
        fields = ["game", "tags", "title", "body", "post_type"]

class PostMediaForm(forms.ModelForm):
    class Meta:
        model = PostMedia
        fields = ["image", "caption"]

PostMediaFormSet = inlineformset_factory(
    Post,
    PostMedia,
    form=PostMediaForm,
    extra=3,
    can_delete=True
)

class CommentForm(forms.ModelForm):
    body = forms.CharField(
        label="Twój komentarz",
        help_text="Maksymalnie 500 znaków.",
        widget=forms.Textarea(attrs={
            "rows": 4,
            "class": "form-control",
            "placeholder": "Dołącz do dyskusji",
        }),
        max_length=500,
    )
    class Meta:
        model = Comment
        fields = ["body"]
