from django import forms
from django.contrib.auth import authenticate

from .models import Credencial


class CredencialForm(forms.ModelForm):
    class Meta:
        model = Credencial
        fields = ['nome', 'link', 'usuario', 'senha', 'observacao', 'dominio', 'seletor_usuario', 'seletor_senha', 'seletor_entrar', 'entrar_automatico']
        widgets = {
            'nome': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ex: Banco Santander'}),
            'link': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://...'}),
            'usuario': forms.TextInput(attrs={'class': 'form-control'}),
            'senha': forms.TextInput(attrs={'class': 'form-control fw-bold text-danger', 'autocomplete': 'off'}),
            'observacao': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Ex: Token físico na gaveta...'}),
            'dominio': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Vazio = domínio do link'}),
            'seletor_usuario': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ex: #cpf'}),
            'seletor_senha': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ex: input[name=senha]'}),
            'seletor_entrar': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ex: button[type=submit]'}),
            'entrar_automatico': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and not self.is_bound:
            self.initial['senha'] = self.instance.senha_aberta or ''

    def clean_dominio(self):
        return (self.cleaned_data.get('dominio') or '').strip().lower().removeprefix('https://').removeprefix('http://').removeprefix('www.').split('/')[0]


class PinForm(forms.Form):
    senha_crm = forms.CharField(
        label="Sua senha do CRM", widget=forms.PasswordInput(attrs={'class': 'form-control', 'autocomplete': 'current-password'}),
        required=False,
    )
    pin = forms.RegexField(
        regex=r'^\d{4,8}$', label="Novo PIN (4 a 8 números)",
        error_messages={'invalid': 'O PIN deve ter de 4 a 8 números.'},
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'inputmode': 'numeric', 'autocomplete': 'new-password'}),
    )
    pin_confirmacao = forms.CharField(
        label="Repita o PIN", widget=forms.PasswordInput(attrs={'class': 'form-control', 'inputmode': 'numeric', 'autocomplete': 'new-password'}),
    )

    def __init__(self, *args, user=None, exige_senha=True, **kwargs):
        self.user = user
        self.exige_senha = exige_senha
        super().__init__(*args, **kwargs)
        if not exige_senha:
            del self.fields['senha_crm']

    def clean(self):
        dados = super().clean()
        if dados.get('pin') and dados.get('pin') != dados.get('pin_confirmacao'):
            self.add_error('pin_confirmacao', 'Os PINs não conferem.')
        if self.exige_senha:
            senha = dados.get('senha_crm') or ''
            if not senha or not authenticate(username=self.user.get_username(), password=senha):
                self.add_error('senha_crm', 'Senha do CRM incorreta.')
        return dados
