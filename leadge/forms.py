from django import forms
from .models import Banner, TVVideo, TVProgramacaoItem

class TVVideoForm(forms.ModelForm):
    class Meta:
        model = TVVideo
        fields = [
            'titulo', 'video_url', 'video_mp4', 'newsdata_api_key', 'manual_news_ticker',
            'fonte_noticias', 'editoria_noticias', 'noticias_por_intervalo', 'weatherapi_key',
            'vitrine_ativa', 'vitrine_por_intervalo', 'vitrine_segundos',
            'noticias_segundos', 'noticias_horarios',
            'clima_ativo', 'clima_cidade', 'clima_minutos',
            'vitrine_auto', 'vitrine_dia_semana', 'vitrine_hora', 'tela_margem',
            'noticias_cards_ativo', 'barra_ativa', 'barra_noticias_ativa', 'qr_ativo',
        ]
        widgets = {
            'noticias_segundos': forms.NumberInput(attrs={'class': 'form-control', 'min': 5, 'max': 60}),
            'noticias_horarios': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ex.: 6, 12, 17'}),
            'clima_ativo': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'noticias_cards_ativo': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'barra_ativa': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'barra_noticias_ativa': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'qr_ativo': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'clima_cidade': forms.TextInput(attrs={'class': 'form-control'}),
            'clima_minutos': forms.NumberInput(attrs={'class': 'form-control', 'min': 15, 'max': 720, 'step': 5}),
            'vitrine_auto': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'vitrine_dia_semana': forms.Select(attrs={'class': 'form-select'}),
            'vitrine_hora': forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'max': 23}),
            'tela_margem': forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'max': 10, 'step': 0.5}),
            'noticias_por_intervalo': forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'max': 10}),
            'weatherapi_key': forms.PasswordInput(render_value=True, attrs={'class': 'form-control', 'autocomplete': 'off'}),
            'fonte_noticias': forms.Select(attrs={'class': 'form-select'}),
            'editoria_noticias': forms.Select(attrs={'class': 'form-select'}),
            'vitrine_ativa': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'vitrine_por_intervalo': forms.NumberInput(attrs={'class': 'form-control', 'min': 1, 'max': 20}),
            'vitrine_segundos': forms.NumberInput(attrs={'class': 'form-control', 'min': 5, 'max': 60}),
            'titulo': forms.TextInput(attrs={'class': 'form-control'}),
            'video_url': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'Ex: https://www.youtube.com/embed/SEU_ID?autoplay=1&mute=1&loop=1&playlist=SEU_ID'}),
            'video_mp4': forms.ClearableFileInput(attrs={'class': 'form-control'}),
            'newsdata_api_key': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Chave da API NewsData.io'}),
            'manual_news_ticker': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Notícia 1 | Notícia 2 | Notícia 3'}),
        }

    def clean_noticias_horarios(self):
        texto = (self.cleaned_data.get('noticias_horarios') or '').strip()
        if not texto:
            return ''
        horas = []
        for parte in texto.replace(';', ',').split(','):
            limpo = parte.strip().lower().replace('h', '').split(':')[0]
            if not limpo:
                continue
            if not limpo.isdigit() or not 0 <= int(limpo) <= 23:
                raise forms.ValidationError(f'"{parte.strip()}" não é uma hora válida. Use números de 0 a 23, separados por vírgula.')
            horas.append(int(limpo))
        if len(set(horas)) > 6:
            raise forms.ValidationError('No máximo 6 horários por dia.')
        return ', '.join(str(h) for h in sorted(set(horas)))

    def clean_clima_minutos(self):
        valor = self.cleaned_data.get('clima_minutos') or 60
        if valor < 15:
            raise forms.ValidationError('O mínimo é 15 minutos.')
        return valor

    def clean_vitrine_hora(self):
        valor = self.cleaned_data.get('vitrine_hora')
        if valor is None or not 0 <= valor <= 23:
            raise forms.ValidationError('Use uma hora de 0 a 23.')
        return valor

    def clean_tela_margem(self):
        valor = self.cleaned_data.get('tela_margem') or 0
        if not 0 <= valor <= 10:
            raise forms.ValidationError('Use um valor de 0 a 10.')
        return valor

class BannerForm(forms.ModelForm):
    class Meta:
        model = Banner
        fields = ['titulo', 'imagem', 'descricao', 'link', 'ativo', 'ordem']
        widgets = {
            'descricao': forms.Textarea(attrs={'rows': 3}),
            'link': forms.URLInput(attrs={'placeholder': 'https://...'}),
        }


class TVProgramacaoItemForm(forms.ModelForm):
    dias_semana = forms.MultipleChoiceField(
        choices=TVProgramacaoItem.DIAS_SEMANA_CHOICES,
        widget=forms.CheckboxSelectMultiple,
        required=True,
        label="Dias da Semana",
    )

    class Meta:
        model = TVProgramacaoItem
        fields = [
            'titulo',
            'ativo',
            'ordem',
            'video_url',
            'video_mp4',
            'manual_news_ticker',
            'dias_semana',
            'data_inicio',
            'data_fim',
            'horario_inicio',
            'horario_fim',
        ]
        widgets = {
            'titulo': forms.TextInput(attrs={'class': 'form-control'}),
            'ativo': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'ordem': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
            'video_url': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://...'}),
            'video_mp4': forms.ClearableFileInput(attrs={'class': 'form-control'}),
            'manual_news_ticker': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Notícia 1 | Notícia 2'}),
            'data_inicio': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'data_fim': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'horario_inicio': forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}),
            'horario_fim': forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and self.instance.dias_semana:
            self.initial['dias_semana'] = [
                dia.strip() for dia in self.instance.dias_semana.split(',') if dia.strip()
            ]

    def clean_dias_semana(self):
        dias = self.cleaned_data.get('dias_semana', [])
        if not dias:
            raise forms.ValidationError("Selecione ao menos um dia da semana.")
        return ','.join(dias)
