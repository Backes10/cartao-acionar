"""Serve a pasta docs/ como o servidor da Acionar: com senha, menos nas páginas abertas.

Para testar no computador o que muda com a senha (o aviso "o app precisa da
senha", a instalação de versão nova). Não é o servidor de verdade: lá quem pede
a senha é o nginx, configurado pelo Henrique. Mas as regras são as mesmas, e
vêm de servidor/ABERTOS.txt, a lista que o build.py também confere.

    python servidor/servir-com-senha.py 8125

Usuário "acionar". A senha é a do arquivo dist/senha-local.txt, lido a cada
pedido; sem ele, "teste". Trocar o arquivo no meio do teste simula o
navegador que esqueceu a senha, e deixá-lo vazio tira a senha de tudo (para
simular quem acabou de digitá-la, num navegador que não mostra a janela).
Só para teste local, não é a de produção.
"""

import base64
import functools
import http.server
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(RAIZ, 'docs')
ARQUIVO_SENHA = os.path.join(RAIZ, 'dist', 'senha-local.txt')


def abertos():
    with open(os.path.join(RAIZ, 'servidor', 'ABERTOS.txt'), encoding='utf-8') as f:
        return [l.strip() for l in f if l.strip() and not l.startswith('#')]


def senha_atual():
    try:
        with open(ARQUIVO_SENHA, encoding='utf-8') as f:
            return f.read().strip()
    except OSError:
        return 'teste'


def aberto(caminho):
    caminho = caminho.split('?', 1)[0]
    for regra in abertos():
        if regra.endswith('/') and caminho.startswith(regra):
            return True
        if caminho == regra:
            return True
    return False


class ComSenha(http.server.SimpleHTTPRequestHandler):
    def _autorizado(self):
        if aberto(self.path) or not senha_atual():
            return True
        esperado = 'Basic ' + base64.b64encode(('acionar:' + senha_atual()).encode()).decode()
        return self.headers.get('Authorization') == esperado

    def _pedir_senha(self):
        self.send_response(401)
        self.send_header('WWW-Authenticate', 'Basic realm="Cartao Acionar"')
        self.send_header('Content-Type', 'text/plain; charset=utf-8')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write('Precisa da senha.'.encode('utf-8'))

    def do_GET(self):
        if self._autorizado():
            super().do_GET()
        else:
            self._pedir_senha()

    def do_HEAD(self):
        if self._autorizado():
            super().do_HEAD()
        else:
            self._pedir_senha()

    def end_headers(self):
        # Como o Hestia: guardar .js, .css, .json e imagem por dez anos.
        if self.path.split('?', 1)[0].endswith(('.js', '.css', '.json', '.png', '.svg')):
            self.send_header('Cache-Control', 'max-age=315360000')
        super().end_headers()


if __name__ == '__main__':
    porta = int(sys.argv[1]) if len(sys.argv) > 1 else 8125
    manipulador = functools.partial(ComSenha, directory=SITE)
    print('servindo %s em http://localhost:%d (senha nas paginas fechadas)' % (SITE, porta))
    http.server.ThreadingHTTPServer(('localhost', porta), manipulador).serve_forever()
