#!/usr/bin/env bash
# HISTÓRICO. NÃO É ESTE QUE PUBLICA EM PRODUÇÃO.
#
# Desde 17/12/2026 o servidor usa o atualizador administrado pelo Henrique, em
# /opt/cartao-acionar/, num usuário Linux só do Cartão, com backup, rollback e
# validação própria. Ele foi feito a partir deste script, mas mudar este
# arquivo não muda nada no servidor, e ele não deve ser reinstalado lá. As
# regras que aquele atualizador confere estão no build.py ("contrato com o
# servidor da Acionar"). Fica no repositório só como registro.
#
# Cartão Acionar: atualiza o site a partir do GitHub.
#
# Roda pelo Cron do Hestia, como o usuário dono do domínio, a cada 5 minutos:
#
#     bash /home/USUARIO/cartao-acionar-atualizar.sh
#
# O que ele faz, nesta ordem:
#   1. pergunta ao GitHub qual é o último commit do main (uma resposta de 40
#      bytes). Se é o mesmo da última vez, termina aí;
#   2. se mudou, baixa o pacote daquele commit e separa a pasta docs/, que é o
#      site pronto, gerado pelo build.py;
#   3. confere o pacote, e recusa publicar se algo estiver fora do previsto;
#   4. copia para o public_html, na ordem segura, trocando só o que mudou.
#
# O que ele NÃO faz: não executa nada do que baixa (são só arquivos estáticos:
# html, js, css, json, imagens), não apaga arquivo do public_html e não mexe
# em nada fora dele.
#
# Para conferir: cat ~/.cartao-acionar/ultima-checagem
# Histórico de publicações e recusas: ~/.cartao-acionar/registro.log
# Para forçar republicar o último commit: rm ~/.cartao-acionar/publicado
#
# Precisa de: bash, curl, tar (GNU), find, cmp. Todos vêm no Debian/Ubuntu.

set -euo pipefail
umask 022

REPO="${REPO:-Backes10/cartao-acionar}"
RAMO="${RAMO:-main}"
DOMINIO="${DOMINIO:-cartao.acionarseguros.com.br}"
DESTINO="${DESTINO:-$HOME/web/$DOMINIO/public_html}"
ESTADO="${ESTADO:-$HOME/.cartao-acionar}"
# O site tem cerca de 1 MB. Muito acima disso, algo entrou sem ninguém ver.
TETO_KB=5120

mkdir -p "$ESTADO"
agora() { date '+%Y-%m-%d %H:%M:%S'; }
# Sobrescrito a cada execução: a resposta para "está funcionando?".
situacao() { echo "$(agora) $*" > "$ESTADO/ultima-checagem"; }
# Só o que importa guardar: publicações e recusas. Sai também na tela, e o
# Cron do Hestia manda por e-mail se os relatórios dele estiverem ligados.
anotar() { echo "$(agora) $*" | tee -a "$ESTADO/registro.log"; }

# Uma execução por vez: um download lento não pode encavalar com o próximo.
if command -v flock >/dev/null 2>&1; then
  exec 9>"$ESTADO/trava"
  flock -n 9 || exit 0
fi

if [ ! -d "$DESTINO" ]; then
  situacao "ERRO: a pasta do site não existe: $DESTINO"
  echo "ERRO: a pasta do site não existe: $DESTINO" >&2
  exit 1
fi

# ---- 1. tem commit novo? ----
SHA="$(curl -fsS --max-time 20 -H 'Accept: application/vnd.github.sha' \
  "https://api.github.com/repos/$REPO/commits/$RAMO" 2>/dev/null || true)"
if ! printf '%s' "$SHA" | grep -Eq '^[0-9a-f]{40}$'; then
  # Rede fora ou limite da API do GitHub (60 consultas por hora por IP).
  # Passageiro: tenta de novo na próxima rodada, sem alarde.
  situacao "sem resposta do GitHub; tento de novo na próxima rodada"
  exit 0
fi
if [ "$SHA" = "$(cat "$ESTADO/publicado" 2>/dev/null || true)" ]; then
  situacao "em dia com o commit $SHA"
  exit 0
fi
# Commit recusado não é baixado de novo a cada 5 minutos: espera um novo.
if [ "$SHA" = "$(cat "$ESTADO/recusado" 2>/dev/null || true)" ]; then
  situacao "o commit $SHA foi recusado (ver registro.log); esperando um novo"
  exit 0
fi

recusar() {
  echo "$SHA" > "$ESTADO/recusado"
  anotar "RECUSADO $SHA: $*. O site continua como estava."
  situacao "recusado $SHA: $*"
  exit 1
}

# ---- 2. baixar e separar o docs/ ----
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
if ! curl -fsSL --max-time 120 "https://codeload.github.com/$REPO/tar.gz/$SHA" -o "$TMP/pacote.tgz"; then
  situacao "o download do commit $SHA falhou; tento de novo na próxima rodada"
  exit 0
fi
mkdir "$TMP/site"
tar -xzf "$TMP/pacote.tgz" -C "$TMP/site" --strip-components=2 --wildcards '*/docs/*' 2>/dev/null \
  || recusar "o pacote não tem a pasta docs/"
cd "$TMP/site"

# ---- 3. conferir antes de publicar ----
for f in index.html sw.js app.js comum.js manifest.webmanifest data/seguradoras.json \
         t/index.html a/index.html; do
  [ -f "$f" ] || recusar "falta o arquivo $f"
done
# O endereço gravado no cartão e no QR tem de ser este domínio. Uma versão que
# grave outro (a cópia de teste, um commit antigo) faria cartão com QR morto.
grep -qF "RAIZ_PUBLICA = 'https://$DOMINIO/'" app.js \
  || recusar "o app grava no cartão um endereço diferente de https://$DOMINIO/"
V_SW="$(sed -n "s/.*VERSAO = 'acionar-\(v[0-9A-Za-z.]*\)'.*/\1/p" sw.js | head -n 1)"
V_APP="$(sed -n "s/.*VERSAO_APP = '\(v[0-9A-Za-z.]*\)'.*/\1/p" app.js | head -n 1)"
if [ -z "$V_SW" ] || [ "$V_SW" != "$V_APP" ]; then
  recusar "as versões divergem (sw.js=${V_SW:-?}, app.js=${V_APP:-?})"
fi
# Só os tipos que o site usa. Qualquer outro (um .php, um .sh) não sai daqui.
ESTRANHOS="$(find . -type f ! -name CNAME \
  | grep -Ev '\.(html|js|css|json|webmanifest|png|jpg|jpeg|webp|svg|ico)$' || true)"
[ -z "$ESTRANHOS" ] || recusar "tipo de arquivo não previsto: $(echo $ESTRANHOS)"
KB="$(du -sk . | cut -f1)"
[ "$KB" -le "$TETO_KB" ] || recusar "o pacote tem ${KB} KB, acima do teto de ${TETO_KB} KB"

# ---- 4. publicar, na ordem segura ----
# Cada arquivo entra inteiro, de uma vez (cópia ao lado + mv): ninguém recebe
# um app.js pela metade, que o navegador guardaria por dez anos. E só troca o
# que mudou, para não mexer na data dos outros.
TROCADOS=0
copiar() {
  local rel="$1" alvo="$DESTINO/$1"
  if [ -f "$alvo" ] && cmp -s "$rel" "$alvo"; then return 0; fi
  mkdir -p "$(dirname "$alvo")"
  cp "$rel" "$alvo.novo.$$"
  chmod 644 "$alvo.novo.$$"
  mv -f "$alvo.novo.$$" "$alvo"
  TROCADOS=$((TROCADOS + 1))
}
# Primeiro o que as páginas pedem, depois as páginas, e o sw.js por último.
# Página nova antes do styles.css novo deixaria alguém com o CSS velho sob o
# endereço novo; sw.js novo antes da página nova faria o service worker novo
# guardar a página velha. O CNAME é só do GitHub Pages e fica de fora.
while IFS= read -r rel; do copiar "$rel"; done \
  < <(find . -type f ! -name '*.html' ! -name sw.js ! -name CNAME | sed 's|^\./||' | sort)
while IFS= read -r rel; do copiar "$rel"; done \
  < <(find . -type f -name '*.html' | sed 's|^\./||' | sort)
copiar sw.js

echo "$SHA" > "$ESTADO/publicado"
rm -f "$ESTADO/recusado"
if [ "$TROCADOS" -gt 0 ]; then
  anotar "publicado $SHA: versão $V_APP, $TROCADOS arquivo(s) trocado(s)"
fi
situacao "publicado $SHA: versão $V_APP"
