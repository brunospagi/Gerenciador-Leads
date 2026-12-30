"""Cifragem das senhas dos portais (Fernet / AES-128-CBC + HMAC).

Chave: variável de ambiente CREDENCIAIS_CHAVE (gere com
`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`).
Sem ela, a chave é derivada do SECRET_KEY — funciona, mas trocar o SECRET_KEY
deixaria as senhas ilegíveis. Por isso o MultiFernet sempre tenta as duas: dá para
passar a usar CREDENCIAIS_CHAVE depois e rodar `manage.py cifrar_credenciais` para
recifrar tudo com a chave nova.
"""
import base64
import hashlib
import os

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings

PREFIXO = 'fernet:'


def _chaves():
    chaves = []
    env = os.environ.get('CREDENCIAIS_CHAVE', '').strip()
    if env:
        chaves.append(Fernet(env.encode()))
    derivada = base64.urlsafe_b64encode(
        hashlib.sha256(('credenciais:' + settings.SECRET_KEY).encode()).digest()
    )
    chaves.append(Fernet(derivada))
    return MultiFernet(chaves)


def esta_cifrada(valor):
    return bool(valor) and valor.startswith(PREFIXO)


def cifrar(texto):
    if texto is None or esta_cifrada(texto):
        return texto
    return PREFIXO + _chaves().encrypt(texto.encode()).decode()


def decifrar(valor):
    """Devolve o texto aberto. Valores antigos (sem prefixo) são texto puro e voltam como estão."""
    if not esta_cifrada(valor):
        return valor
    try:
        return _chaves().decrypt(valor[len(PREFIXO):].encode()).decode()
    except InvalidToken:
        return None


def recifrar(valor):
    """Recifra com a chave principal atual (útil depois de definir CREDENCIAIS_CHAVE)."""
    aberto = decifrar(valor)
    if aberto is None:
        return valor
    return PREFIXO + _chaves().encrypt(aberto.encode()).decode()
