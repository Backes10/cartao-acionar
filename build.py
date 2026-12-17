"""Monta o app inteiro num unico arquivo HTML.

Para que serve: hospedagem que aceita um arquivo so, e o Artifact do Claude,
que embrulha o conteudo num <html>/<head>/<body> proprio e bloqueia qualquer
requisicao externa. O CSS, o JavaScript, os dois JSON de dados e o logo entram
todos embutidos.

    python build.py

Sai em dist/cartao-acionar.html

Gera tambem:
  docs/                               o site, que o GitHub Pages serve
  dist/cartao-acionar-site-vNN.zip    o mesmo site num zip, para o servidor
                                      da Acionar (ver servidor/INSTALACAO-HESTIA.md)

O que o arquivo unico NAO tem: service worker e manifest, ou seja, nao funciona
offline e nao instala como app de verdade. Para producao use a pasta completa
numa hospedagem estatica com HTTPS. Veja o README.
"""

import base64
import json
import os
import posixpath
import re
import shutil
import subprocess
import zipfile

RAIZ = os.path.dirname(os.path.abspath(__file__))

# O que vai para o ar. Lista explicita: publicar a pasta inteira levaria
# build.py, PLANO.md, o zip e a pasta .claude para um endereco publico.
PUBLICAVEIS = [
    'index.html',
    'comum.js',   # regras compartilhadas com a pagina do link
    'app.js',
    'styles.css',
    'sw.js',
    'manifest.webmanifest',
    'data',
    'assets',   # inclui assets/seguradoras/
    'qr.js',      # gerador de QR do convite de indicacao, usado pelo cartao
    't',          # a pagina do link que o cliente recebe no WhatsApp
    'a',          # a pagina da indicacao, onde cai quem escaneia o QR
    'telefones',  # redirecionamentos de enderecos antigos, para nao quebrar
    'c',          # link ja enviado
]

# So estes tipos saem de dentro de pastas. Ja aconteceu de dois PDFs de origem
# (o cartao antigo e o logo vetorizado) ficarem em assets/ e irem para o ar num
# endereco publico, 4,3 MB em cada deploy — provavel causa do estouro de credito
# da hospedagem. Arquivo de origem mora em fontes/, que nao e publicavel.
EXTENSOES_OK = {'.png', '.jpg', '.jpeg', '.webp', '.svg', '.ico', '.json',
                # a pasta c/ tem pagina propria; sao os mesmos tipos que ja saem
                # na raiz do site, entao nao afrouxam o filtro contra PDF
                '.html', '.js', '.css'}


def ler(*caminho):
    with open(os.path.join(RAIZ, *caminho), encoding='utf-8') as f:
        return f.read()


def data_uri(*caminho):
    with open(os.path.join(RAIZ, *caminho), 'rb') as f:
        return 'data:image/png;base64,' + base64.b64encode(f.read()).decode('ascii')


html = ler('index.html')
css = ler('styles.css')
comum = ler('comum.js')
qr = ler('qr.js')
js = ler('app.js')
produtos = json.loads(ler('data', 'produtos.json'))
seguradoras = json.loads(ler('data', 'seguradoras.json'))
logo = data_uri('assets', 'logo-acionar.png')

# Logos das seguradoras viram data URI no arquivo unico: o Artifact bloqueia
# qualquer requisicao externa, inclusive para arquivo do proprio projeto.
logos_cia = {}
dir_cia = os.path.join(RAIZ, 'assets', 'seguradoras')
if os.path.isdir(dir_cia):
    for nome in sorted(os.listdir(dir_cia)):
        if nome.lower().endswith('.png'):
            logos_cia['assets/seguradoras/' + nome] = data_uri('assets', 'seguradoras', nome)

# Só o conteúdo do <body>: o Artifact fornece o próprio esqueleto da página.
corpo = re.search(r'<body[^>]*>(.*)</body>', html, re.S).group(1)
corpo = re.sub(r'<script[^>]*src=[\'"](?:app|comum)\.js[\'"][^>]*>\s*</script>', '', corpo)

titulo = re.search(r'<title>(.*?)</title>', html, re.S).group(1).strip()


def sem_fechar_script(texto):
    """`</script>` dentro de string JS encerraria a tag antes da hora."""
    return texto.replace('</script>', '<\\/script>')


dados = {
    'produtos': {k: v for k, v in produtos.items() if not k.startswith('_')},
    'seguradoras': {k: v for k, v in seguradoras.items() if not k.startswith('_')},
}

# Troca o caminho do logo pelo data URI, senao o arquivo unico tenta buscar
# assets/seguradoras/*.png e o CSP do Artifact recusa.
for cia in dados['seguradoras'].get('seguradoras', []):
    if cia.get('logo') in logos_cia:
        cia['logo'] = logos_cia[cia['logo']]

partes = [
    # Precisa ser a primeira coisa do arquivo. Sem isso, servidor que nao manda
    # charset no cabecalho faz o navegador adivinhar windows-1252 e todo acento
    # vira lixo ("Cartao" saiu "CartÃ£o" no primeiro teste).
    '<meta charset="utf-8">',
    '<title>%s</title>' % titulo,
    '<style>\n%s\n</style>' % css,
    corpo.strip(),
    '<script>\nwindow.DADOS_EMBUTIDOS = %s;\nwindow.LOGO_EMBUTIDO = %s;\n</script>'
    % (sem_fechar_script(json.dumps(dados, ensure_ascii=False, separators=(',', ':'))),
       json.dumps(logo)),
    # comum.js e qr.js antes de app.js: app.js chama telParaDiscagem e
    # companhia, e gerarQR/desenharQR para o convite de indicacao do cartao.
    '<script>\n%s\n</script>' % sem_fechar_script(comum),
    '<script>\n%s\n</script>' % sem_fechar_script(qr),
    '<script>\n%s\n</script>' % sem_fechar_script(js),
]

saida_dir = os.path.join(RAIZ, 'dist')
os.makedirs(saida_dir, exist_ok=True)
saida = os.path.join(saida_dir, 'cartao-acionar.html')
with open(saida, 'w', encoding='utf-8') as f:
    f.write('\n\n'.join(partes) + '\n')

# ---- pasta limpa para publicar ----
# Sai em docs/ porque e de la que o GitHub Pages serve. Assim o site publicado
# contem SO o app: build.py, PLANO.md, README.md e fontes/ ficam no repositorio
# mas fora do ar. Foi exatamente esse tipo de vazamento que publicou dois PDFs
# de origem sem ninguem perceber.
# No Windows o antivirus e o proprio navegador seguram arquivo aberto, e o
# rmtree morria com "Acesso negado" no meio do build. Antes isso derrubava o
# build sem impedir o deploy, e ia para o ar a pasta da build anterior.
# Agora: apaga o que der, sobrescreve o resto, e falha alto se sobrar lixo.
site = os.path.join(RAIZ, 'docs')
if os.path.isdir(site):
    shutil.rmtree(site, ignore_errors=True)
os.makedirs(site, exist_ok=True)

esperados = set()
recusados = []


def permitido(caminho):
    return os.path.splitext(caminho)[1].lower() in EXTENSOES_OK


for nome in PUBLICAVEIS:
    origem = os.path.join(RAIZ, nome)
    destino = os.path.join(site, nome)
    if os.path.isdir(origem):
        for pasta, _, arquivos in os.walk(origem):
            rel_pasta = os.path.relpath(pasta, RAIZ)
            os.makedirs(os.path.join(site, rel_pasta), exist_ok=True)
            for a in arquivos:
                rel = os.path.join(rel_pasta, a).replace('\\', '/')
                if not permitido(a):
                    recusados.append(rel)
                    continue
                shutil.copy2(os.path.join(pasta, a), os.path.join(site, rel_pasta, a))
                esperados.add(rel)
    elif os.path.isfile(origem):
        shutil.copy2(origem, destino)
        esperados.add(nome)
    else:
        raise SystemExit('ERRO: %s nao existe e esta na lista de publicaveis' % nome)

for r in recusados:
    print('  fora do site (extensao nao publicavel): %s' % r)

# ---- dominio proprio ----
# O GitHub Pages le o dominio de um arquivo chamado CNAME na raiz do site. Ele
# nao entra em PUBLICAVEIS porque nao tem extensao e o filtro de EXTENSOES_OK o
# recusaria -- e afrouxar aquele filtro foi o que um dia publicou dois PDFs de
# origem num endereco publico.
#
# Se um dia sair do GitHub Pages, apagar o CNAME da raiz basta: o build para de
# copia-lo e nada mais muda. E se ele existir, o RAIZ_PUBLICA do app.js TEM de
# apontar para o mesmo dominio -- o app avisa nas pendencias quando nao aponta,
# mas aqui a conferencia sai de graca e antes de publicar.
cname = os.path.join(RAIZ, 'CNAME')
if os.path.isfile(cname):
    with open(cname, encoding='utf-8') as f:
        dominio = f.read().strip()
    shutil.copy2(cname, os.path.join(site, 'CNAME'))
    esperados.add('CNAME')
    raiz_app = re.search(r"RAIZ_PUBLICA\s*=\s*'([^']+)'", js)
    if raiz_app and dominio not in raiz_app.group(1):
        raise SystemExit(
            'ERRO: o CNAME diz "%s" e o RAIZ_PUBLICA do app.js diz "%s".\n'
            '       O cartao gravaria um endereco onde o site nao esta, e o QR fica\n'
            '       congelado na imagem: nao ha como corrigir depois de enviado.'
            % (dominio, raiz_app.group(1)))
    print('  dominio proprio: %s' % dominio)

# ---- carimbo de versao nos enderecos ----
# index.html, app.js e styles.css sao baixados e guardados em cache separados.
# Numa troca de versao o aparelho podia ficar com o HTML novo e o JS velho: foi
# o que aconteceu ao remover um botao — o HTML ja nao tinha o elemento, o JS
# antigo ainda o procurava, e um addEventListener nulo derrubou metade do app
# sem nenhuma mensagem na tela.
# Com ?v= no endereco, HTML novo so consegue pedir o JS e o CSS da mesma versao:
# e outro endereco, entao o cache antigo nao serve.
v_app_cedo = re.search(r"VERSAO_APP\s*=\s*'(v[\w.]+)'", ler('app.js'))
carimbo = v_app_cedo.group(1) if v_app_cedo else '0'
alvo_html = os.path.join(site, 'index.html')
with open(alvo_html, encoding='utf-8') as f:
    html_site = f.read()
antes = html_site
html_site = html_site.replace('src="app.js"', 'src="app.js?v=%s"' % carimbo)
html_site = html_site.replace('src="comum.js"', 'src="comum.js?v=%s"' % carimbo)
html_site = html_site.replace('src="qr.js"', 'src="qr.js?v=%s"' % carimbo)
html_site = html_site.replace('href="styles.css"', 'href="styles.css?v=%s"' % carimbo)
if html_site == antes:
    raise SystemExit('ERRO: nao achei app.js/styles.css no index.html para carimbar a versao. '
                     'Sem o carimbo, HTML e JS podem vir de versoes diferentes.')
with open(alvo_html, 'w', encoding='utf-8') as f:
    f.write(html_site)

# O service worker guarda a casca no install pelos MESMOS enderecos que o HTML
# pede. Sem carimbo aqui, ele guardaria "app.js" e o HTML pediria
# "app.js?v=v63": o sw.js trata endereco carimbado como imutavel e procura o
# endereco exato, entao precisa te-lo no cache. E o install passa a buscar um
# endereco que nenhum cache (Cloudflare, navegador) viu ainda.
alvo_sw = os.path.join(site, 'sw.js')
with open(alvo_sw, encoding='utf-8') as f:
    texto_sw = f.read()
for nome in ('styles.css', 'comum.js', 'qr.js', 'app.js'):
    trecho = "  '%s'" % nome
    if texto_sw.count(trecho) != 1:
        raise SystemExit('ERRO: esperava achar %s uma vez na CASCA do sw.js para carimbar.' % nome)
    texto_sw = texto_sw.replace(trecho, "  '%s?v=%s'" % (nome, carimbo))
with open(alvo_sw, 'w', encoding='utf-8') as f:
    f.write(texto_sw)

# As paginas que o cliente e o conhecido abrem (t/ e a/) precisam do mesmo
# carimbo, e mais do que o app: nelas nao ha service worker. O Hestia manda
# `expires max` (dez anos) em todo .js, .css e imagem, entao quem abriu o link
# uma vez ficaria com o pagina.js daquele dia para sempre, ao lado de um
# HTML e de um JSON novos. Com ?v= cada versao e um endereco diferente.
for pagina, trocas in (
        ('t/index.html', ('src="../comum.js"', 'src="pagina.js"', 'href="pagina.css"')),
        ('a/index.html', ('src="../comum.js"', 'src="pagina.js"', 'href="../t/pagina.css"'))):
    alvo = os.path.join(site, pagina)
    with open(alvo, encoding='utf-8') as f:
        texto = f.read()
    for trecho in trocas:
        if texto.count(trecho) != 1:
            raise SystemExit('ERRO: esperava achar %s uma vez em %s para carimbar a versao.'
                             % (trecho, pagina))
        atributo, endereco = trecho[:-1].split('="')
        texto = texto.replace(trecho, '%s="%s?v=%s"' % (atributo, endereco, carimbo))
    with open(alvo, 'w', encoding='utf-8') as f:
        f.write(texto)

# Sobra de build anterior nao pode ir para o ar sem ninguem ver.
sobrando = []
for pasta, _, arquivos in os.walk(site):
    for a in arquivos:
        rel = os.path.relpath(os.path.join(pasta, a), site).replace('\\', '/')
        if rel not in esperados:
            sobrando.append(rel)
if sobrando:
    raise SystemExit('ERRO: sobrou em dist/site sem estar previsto: %s' % ', '.join(sobrando))

peso = sum(os.path.getsize(os.path.join(p, a))
           for p, _, arqs in os.walk(site) for a in arqs)
# Guarda-chuva de tamanho: o site e um app de formulario com alguns logos.
# Se passar disso, algo grande entrou sem ninguem perceber.
if peso > 2 * 1024 * 1024:
    raise SystemExit('ERRO: dist/site com %.1f MB, acima do teto de 2 MB. '
                     'Confira o que entrou.' % (peso / 1024 / 1024))

# As versoes tem de bater, senao o diagnostico acusa aparelho desatualizado
# num aparelho que acabou de atualizar.
v_sw = re.search(r"VERSAO\s*=\s*'acionar-(v[\w.]+)'", ler('sw.js'))
v_app = re.search(r"VERSAO_APP\s*=\s*'(v[\w.]+)'", ler('app.js'))
v_sw = v_sw.group(1) if v_sw else '?'
v_app = v_app.group(1) if v_app else '?'
if v_sw != v_app:
    raise SystemExit('ERRO: sw.js=%s e app.js=%s divergem. O diagnostico vai acusar '
                     'aparelho desatualizado num aparelho recem-atualizado.' % (v_sw, v_app))

# ---- contrato com o servidor da Acionar ----
# O atualizador do servidor (/opt/cartao-acionar, administrado pelo Henrique)
# confere cada commit e RECUSA o que fugir destas regras: o site fica parado
# na versao anterior e so os registros do servidor dizem por que. Conferir
# aqui, antes do push, e o que evita descobrir isso em producao.
# Fonte: handoff tecnico de infraestrutura de 17/12/2026, secoes 08 a 10.
# Mudar alguma destas regras e combinar antes com quem administra o servidor.
DOMINIO_PRODUCAO = 'cartao.acionarseguros.com.br'
OBRIGATORIOS = ['index.html', 'sw.js', 'app.js', 'comum.js', 'manifest.webmanifest',
                'data/seguradoras.json', 't/index.html', 'a/index.html']
EXTENSOES_SERVIDOR = {'.html', '.js', '.css', '.json', '.webmanifest', '.png', '.jpg',
                      '.jpeg', '.webp', '.svg', '.ico'}
problemas = []
publicaveis = sorted(r for r in esperados if r not in ('CNAME', 'robots.txt'))
for rel in OBRIGATORIOS:
    if rel not in esperados:
        problemas.append('falta %s' % rel)
for rel in publicaveis:
    if os.path.splitext(rel)[1].lower() not in EXTENSOES_SERVIDOR:
        problemas.append('extensao nao aceita pelo servidor: %s' % rel)
    if len(rel) > 240 or any(not re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]*', c)
                             for c in rel.split('/')):
        problemas.append('nome fora do padrao do servidor (ASCII, sem espaco nem acento): %s' % rel)
    if rel.endswith(('.json', '.webmanifest')):
        try:
            with open(os.path.join(site, rel), encoding='utf-8') as f:
                json.load(f)
        except ValueError as erro:
            problemas.append('JSON invalido em %s: %s' % (rel, erro))
if len(publicaveis) > 500:
    problemas.append('%d arquivos, acima do limite de 500' % len(publicaveis))
with open(os.path.join(site, 'app.js'), encoding='utf-8') as f:
    js_site = f.read()
with open(os.path.join(site, 'sw.js'), encoding='utf-8') as f:
    sw_site = f.read()
# O validador procura estas tres declaracoes como TEXTO LITERAL, e cada uma
# uma vez so: aspas duplas, outro espacamento ou uma segunda ocorrencia (num
# comentario, por exemplo) e o commit e recusado, mesmo com o JS funcionando.
if js_site.count("RAIZ_PUBLICA = 'https://%s/'" % DOMINIO_PRODUCAO) != 1:
    problemas.append("app.js precisa ter, uma vez e exatamente assim: "
                     "RAIZ_PUBLICA = 'https://%s/'" % DOMINIO_PRODUCAO)
if len(re.findall(r"VERSAO_APP\s*=\s*'v[\w.]+'", js_site)) != 1:
    problemas.append("app.js precisa ter uma declaracao so de VERSAO_APP = 'vNN'")
if len(re.findall(r"\bVERSAO\s*=\s*'acionar-v[\w.]+'", sw_site)) != 1:
    problemas.append("sw.js precisa ter uma declaracao so de VERSAO = 'acionar-vNN'")
# O servidor pede senha para o app, mas NAO para as paginas que o cliente e o
# conhecido abrem. Elas so podem pedir arquivos da lista de abertos: um
# arquivo fechado ali faria o cliente dar com uma janela de senha ao tocar no
# link do cartao. A lista e servidor/ABERTOS.txt, combinada com o Henrique.
with open(os.path.join(RAIZ, 'servidor', 'ABERTOS.txt'), encoding='utf-8') as f:
    ABERTOS = [l.strip() for l in f if l.strip() and not l.startswith('#')]


def esta_aberto(caminho):
    return any(caminho.startswith(r) if r.endswith('/') else caminho == r for r in ABERTOS)


for pagina in ('t/index.html', 'a/index.html', 'c/index.html', 'telefones/index.html',
               't/pagina.js', 'a/pagina.js'):
    pasta = '/' + posixpath.dirname(pagina) + '/'
    if not esta_aberto('/' + pagina):
        problemas.append('%s precisa ficar fora da senha (servidor/ABERTOS.txt)' % pagina)
    with open(os.path.join(site, pagina), encoding='utf-8') as f:
        texto_pagina = f.read()
    if pagina.endswith('.html'):
        refs = re.findall(r'(?:src|href)="([^"]+)"', texto_pagina)
    else:
        refs = re.findall(r"""['"](\.\./[^'"]+)['"]""", texto_pagina)
    refs += re.findall(r"""location\.replace\(\s*['"]([^'"]+)['"]""", texto_pagina)
    for ref in refs:
        if re.match(r'^(https?:|mailto:|tel:|data:|#)', ref):
            continue
        sem_query = ref.split('?')[0].split('#')[0]
        alvo = posixpath.normpath(posixpath.join(pasta, sem_query))
        if sem_query.endswith('/'):
            alvo += '/'
        if not esta_aberto(alvo):
            problemas.append('%s pede %s, que fica atras da senha' % (pagina, alvo))

if problemas:
    raise SystemExit('ERRO: o servidor da Acionar recusaria esta versao:\n  - '
                     + '\n  - '.join(problemas))

# ---- versao esquecida ----
# O servidor da Acionar publica sozinho o docs/ de cada push (ver
# servidor/cartao-acionar-atualizar.sh). Mudar o app SEM subir a versao e o
# pior que pode ir para o ar: o service worker trata app.js?v=v63 como
# imutavel, entao o celular revalida o index.html, recebe o HTML novo, e
# continua com o JavaScript velho do mesmo carimbo. HTML novo rodando JS velho
# derruba o app sem mensagem nenhuma.
# A comparacao e com o que ja foi publicado (origin/main), e nao com o docs/
# anterior: assim da para refazer o build quantas vezes quiser enquanto a
# versao nova ainda nao subiu. data/ fica de fora porque vai sempre pela rede,
# e trocar telefone de seguradora nao pede versao nova.
def publicado(rel):
    try:
        r = subprocess.run(['git', 'show', 'origin/main:docs/' + rel], cwd=RAIZ,
                           capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.replace(b'\r\n', b'\n') if r.returncode == 0 else None


sw_publicado = publicado('sw.js')
v_publicada = re.search(rb"VERSAO\s*=\s*'acionar-(v[\w.]+)'", sw_publicado or b'')
if v_publicada and v_publicada.group(1).decode() == v_app:
    mudaram = []
    for rel in sorted(esperados):
        if rel.startswith('data/') or rel == 'CNAME':
            continue
        with open(os.path.join(site, rel), 'rb') as f:
            agora = f.read().replace(b'\r\n', b'\n')
        if publicado(rel) != agora:
            mudaram.append(rel)
    if mudaram:
        raise SystemExit(
            'ERRO: o app mudou e a versao continua %s, a mesma que ja esta publicada.\n'
            '       Mudaram: %s\n'
            '       Suba VERSAO em sw.js e VERSAO_APP em app.js (os dois iguais) e rode de novo.\n'
            '       Sem isso os celulares ficam com o HTML novo e o JavaScript velho.'
            % (v_app, ', '.join(mudaram)))

# ---- pacote para o servidor proprio (Hestia) ----
# O conteudo de docs/ num zip, com index.html na raiz do zip: extraido dentro
# do public_html do subdominio, o site fica no lugar certo. E isto que se manda
# a cada versao nova. O CNAME fica de fora porque so o GitHub Pages o le.
# Passo a passo do servidor: servidor/INSTALACAO-HESTIA.md
#
# A ORDEM dentro do zip importa, porque quem extrai grava na ordem do zip e o
# site esta no ar enquanto isso. Primeiro tudo o que o HTML pede, depois os
# HTML, e o sw.js por ultimo. HTML novo antes do styles.css novo deixaria
# alguem receber o CSS velho sob o endereco ?v= novo, e o servidor manda
# guardar .css por dez anos. E sw.js novo antes do HTML novo faria o service
# worker novo guardar o index.html velho no cache da versao nova.
def ordem_no_zip(rel):
    if rel == 'sw.js':
        return (2, rel)
    if rel.endswith('.html'):
        return (1, rel)
    return (0, rel)

raiz_publica = re.search(r"RAIZ_PUBLICA\s*=\s*'([^']+)'", js)
raiz_publica = raiz_publica.group(1) if raiz_publica else '?'
pacote = os.path.join(saida_dir, 'cartao-acionar-site-%s.zip' % v_app)
with zipfile.ZipFile(pacote, 'w', zipfile.ZIP_DEFLATED) as z:
    for rel in sorted(esperados, key=ordem_no_zip):
        if rel != 'CNAME':
            z.write(os.path.join(site, rel), rel)

kb = os.path.getsize(saida) / 1024
print('gerado: %s  (%.0f KB)' % (os.path.relpath(saida, RAIZ), kb))
print('pacote do servidor: %s  (%.0f KB)'
      % (os.path.relpath(pacote, RAIZ), os.path.getsize(pacote) / 1024))
print('  endereco gravado no cartao e no QR: %s' % raiz_publica)
print('pasta do site: %s' % os.path.relpath(site, RAIZ))
print('  versao sw.js=%s  app.js=%s  %s' % (v_sw, v_app, 'ok' if v_sw == v_app else '<<< DIVERGEM'))
print('  produtos:    %d' % len(dados['produtos']['produtos']))
print('  seguradoras: %d' % len(dados['seguradoras']['seguradoras']))
print('  logo:        %.0f KB embutido' % (len(logo) * 0.75 / 1024))
# Conferencia: o Artifact fornece o esqueleto da pagina, e nada pode sobrar
# apontando para arquivo externo. Cuidado ao mexer: '<head' tambem casa com
# '<header', e 'data/produtos.json' aparece no ramo de fetch, que no arquivo
# unico e codigo morto (a mensagem de erro cita o caminho). Sao aceitaveis.
conteudo = open(saida, encoding='utf-8').read()
for proibido in ('<html', '<head>', '<body', 'src="app.js"', 'href="styles.css"',
                 'href="manifest.webmanifest"'):
    if proibido in conteudo:
        print('  ATENCAO: ainda contem %r' % proibido)
if 'fetch(' in conteudo and 'window.DADOS_EMBUTIDOS' not in conteudo:
    print('  ATENCAO: faz fetch sem os dados embutidos')
