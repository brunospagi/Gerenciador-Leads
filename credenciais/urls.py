from django.urls import path
from . import views

urlpatterns = [
    path('', views.CredencialListView.as_view(), name='credencial_list'),
    path('novo/', views.CredencialCreateView.as_view(), name='credencial_create'),
    path('editar/<int:pk>/', views.CredencialUpdateView.as_view(), name='credencial_update'),
    path('excluir/<int:pk>/', views.CredencialDeleteView.as_view(), name='credencial_delete'),
    path('meu-pin/', views.pin_view, name='credencial_pin'),
    path('conectar-extensao/', views.conectar_extensao_view, name='credencial_conectar'),
    path('historico/', views.usos_view, name='credencial_usos'),
    path('simulacoes/', views.relatorio_simulacoes_view, name='relatorio_simulacoes'),
    path('api/simulacoes/', views.api_registrar_simulacao, name='api_registrar_simulacao'),
    path('api/portais/', views.api_portais, name='api_credenciais_portais'),
    path('api/portais/<int:pk>/login/', views.api_login_portal, name='api_credenciais_login'),
]
