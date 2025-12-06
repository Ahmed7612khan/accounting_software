from django import forms
from app.models import *

class OpenAccountForm(forms.ModelForm):

    class Meta:
        model = OpenAccount
        fields = '__all__'