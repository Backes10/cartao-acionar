# Cartão Acionar: instalação no servidor da Acionar (Hestia CP + Cloudflare)

> **Registro histórico. A instalação foi concluída em 17/12/2026**, e o Henrique seguiu um
> desenho próprio, mais isolado: um usuário Linux só para o Cartão e um atualizador
> administrativo em `/opt/cartao-acionar/`, com validação, backup e rollback. Ele substitui o
> script do passo 6. O handoff técnico dele está em `fontes/`, fora do git, porque descreve o
> interior do servidor. Este guia fica como registro do que foi pedido.

- **Para:** Henrique, que administra o servidor
- **De:** Jorge Backes
- **Versão do pacote:** está no nome do zip (`cartao-acionar-site-v63.zip` = versão 63)

---

## O que é, em uma frase

Um site **estático**: HTML, CSS, JavaScript, JSON e PNG, cerca de 1 MB ao todo. **Não usa PHP,
banco de dados nem e-mail.** O servidor só entrega arquivos. O único extra é uma tarefa no Cron
que busca as versões novas no GitHub (passo 6), para você não ser acionado a cada correção. Nenhum dado de cliente
chega ao servidor: o app roda inteiro no celular do vendedor e guarda o que precisa ali mesmo.

## A resposta curta: subdomínio, não pasta

**Recomendo `cartao.acionarseguros.com.br`**, e não `acionarseguros.com.br/cartao`.

O domínio principal roda um WordPress, e é exatamente por isso:

1. **Isolamento dos dados de cliente.** O app guarda no navegador do vendedor o histórico de
   cartões: nome, placa, apólice e WhatsApp de cliente. O navegador separa esses dados **por
   endereço de origem**. Numa pasta do WordPress, app e WordPress seriam a mesma origem, e
   qualquer plugin, tema ou script injetado no WordPress poderia ler esse histórico. Num
   subdomínio, não pode. Com a LGPD, isso decide sozinho.
2. **O WordPress e o Cloudflare do WordPress não interferem.** Cache de página inteira (APO,
   "Cache Everything"), Rocket Loader, plugins de cache e de segurança, regras de
   redirecionamento: tudo o que é configurado para o WordPress atingiria o app numa pasta.
   No subdomínio, cada um tem as suas regras.
3. **O endereço é permanente.** Ele fica gravado no QR code das imagens que os clientes
   recebem, e imagem enviada não se corrige. Com subdomínio, se um dia o app mudar de
   servidor, basta trocar o DNS; o endereço continua o mesmo. Numa pasta, o app fica amarrado
   ao WordPress: uma migração, a restauração de um backup ou uma página nova com o mesmo nome
   derrubam os QR já enviados.
4. **Instala e remove sem tocar no WordPress.**

A pasta funcionaria tecnicamente, mas eu não recomendo.

> **O nome `cartao` já vai gravado dentro do app** (é o endereço que sai no QR). Se a Acionar
> preferir outro nome, **me avise antes de instalar**: eu gero outro pacote em um minuto.
> Instalado com nome diferente do pacote, o app abre, mas avisa que os QR apontam para outro
> endereço.

---

## Resumo das configurações

| Onde | O quê | Valor |
|---|---|---|
| Cloudflare → DNS | registro `A` | `cartao` → mesmo IP do servidor do `acionarseguros.com.br`, **Proxied** (nuvem laranja) |
| Cloudflare → SSL/TLS | modo | **Full (strict)** (ou o que a zona já usa; ver o passo 3) |
| Cloudflare → Cache Rules | regra nova | Hostname igual a `cartao.acionarseguros.com.br` → **Bypass cache** |
| Cloudflare → Configuration Rules | só se o Rocket Loader estiver ligado na zona | mesmo hostname → **Rocket Loader: Off** |
| Hestia → Web | domínio novo | `cartao.acionarseguros.com.br`, **sem** zona DNS, **sem** e-mail |
| Hestia → domínio → template | nginx | `no-php` (nginx + PHP-FPM) ou `default` (nginx + Apache) |
| Hestia → domínio → SSL | certificado | Let's Encrypt ou Certificado de Origem do Cloudflare |
| Hestia → domínio → SSL | redirecionamento | HTTPS automático **ligado** |
| `public_html` do subdomínio | arquivos | conteúdo do `cartao-acionar-site-v63.zip`, com `index.html` direto na raiz |
| Hestia → Cron | atualização automática | `bash /home/USUARIO/cartao-acionar-atualizar.sh` a cada 5 minutos |

O passo a passo de cada item vem a seguir.

---

## Passo a passo

### 1. Cloudflare: o registro DNS

**DNS → Records → Add record**

- Type: `A`
- Name: `cartao`
- IPv4 address: **o mesmo IP** do registro `A` de `acionarseguros.com.br`
- Proxy status: **Proxied** (nuvem laranja)

Se o domínio principal também tiver registro `AAAA` apontando para o servidor, crie o
equivalente. Se não tiver, não crie: a documentação do Hestia avisa que IPv6 mal configurado
faz o Let's Encrypt falhar.

### 2. Hestia: o domínio

**Web → Add Web Domain**

- Domain: `cartao.acionarseguros.com.br`
- **Desmarque** "Create DNS zone": o DNS é o do Cloudflare.
- **Desmarque** "Enable mail for this domain".
- Save.

**De preferência, num usuário do Hestia diferente do usuário do WordPress** (por exemplo, um
usuário `cartao`). Assim, se o WordPress for invadido, quem invadiu não consegue alterar os
arquivos do app. Se der trabalho, o mesmo usuário também funciona.

Depois, em **Edit** do domínio, nas opções avançadas, escolha o template do nginx:

- servidor **nginx + PHP-FPM**: template **`no-php`**;
- servidor **nginx + Apache**: template **`default`**.

### 3. SSL

Use o mesmo método que já funciona para `acionarseguros.com.br`. Os dois caminhos que a
documentação do Hestia descreve:

**a) Let's Encrypt** (Edit do domínio → *Enable SSL for this domain* → *Use Let's Encrypt*)

O Let's Encrypt valida por HTTP, e o proxy do Cloudflare atrapalha. Então:

1. no Cloudflare, deixe o registro `cartao` como **DNS only** (nuvem cinza);
2. espere uns 5 minutos;
3. peça o certificado no Hestia;
4. volte o registro para **Proxied** (nuvem laranja).

**b) Certificado de Origem do Cloudflare** (SSL/TLS → Origin Server → Create Certificate)

Se a zona já usa um certificado de origem para `*.acionarseguros.com.br`, ele já cobre o
subdomínio. Cole o certificado e a chave no Edit do domínio, no Hestia, e no campo
*SSL Certificate Authority / Intermediate* cole o
[origin_ca_rsa_root.pem](https://developers.cloudflare.com/ssl/static/origin_ca_rsa_root.pem).

Em qualquer dos dois casos:

- ligue **Enable automatic HTTPS redirection** no Hestia;
- o modo do Cloudflare (SSL/TLS → Overview) deve ser **Full (strict)**.

> Se a zona estiver em **Flexible**, **não** ligue o redirecionamento HTTPS no Hestia: o
> Cloudflare fala HTTP com o servidor, o servidor manda para HTTPS, e a página entra em loop.

**O HTTPS é obrigatório.** Sem ele o app não instala no celular, não funciona sem internet e
não consegue anexar o cartão no WhatsApp.

### 4. Cloudflare: a regra de cache (a mais importante)

**Caching → Cache Rules → Create rule** (em painéis mais novos: **Rules → Cache Rules**)

- Rule name: `Cartão Acionar sem cache`
- When incoming requests match: **Custom filter expression**
  - Field `Hostname`, Operator `equals`, Value `cartao.acionarseguros.com.br`
- Cache eligibility: **Bypass cache**
- Deploy

**Por que ela é obrigatória:** o template do Hestia manda `expires max` (dez anos) em todo
`.js`, `.css` e imagem. O Cloudflare respeitaria isso e guardaria na borda, por tempo
indeterminado, o `sw.js`, que é o arquivo que avisa os celulares que existe versão nova.
Sem esta regra, a primeira versão instalada fica para sempre: correção de telefone de
seguradora não chega a ninguém.

O site é pequeno, e o próprio app já guarda os arquivos no celular. Passar direto pelo cache
do Cloudflare não pesa no servidor.

**Se o Rocket Loader estiver ligado na zona** (Speed → Optimization), desligue-o para este
host: **Rules → Configuration Rules → Create rule**, mesmo filtro de hostname, *Rocket Loader:
Off*. Ele reescreve as tags `<script>` e o app depende da ordem em que elas rodam.

Também não aplique a este host desafio de JavaScript ("I'm Under Attack"): o app busca
arquivos em segundo plano, e essas buscas não sabem responder a um desafio.

### 5. Subir os arquivos

O zip tem `index.html` **na raiz**. Ele deve ser extraído **dentro** de `public_html`, e não
numa subpasta.

**Pelo gerenciador de arquivos do Hestia** (botão *Files*):

1. entre em `web/cartao.acionarseguros.com.br/public_html/`;
2. apague a página padrão que o Hestia criou (`index.html`);
3. envie `cartao-acionar-site-v63.zip` e extraia ali mesmo;
4. apague o zip.

**Ou por SSH**, com o zip já copiado para o servidor (troque `USUARIO` e o caminho do zip):

```bash
cd /home/USUARIO/web/cartao.acionarseguros.com.br/public_html \
  && unzip -o /caminho/do/cartao-acionar-site-v63.zip \
  && chown -R USUARIO:USUARIO .
```

No fim, `public_html` deve ficar assim:

```
public_html/
├── index.html
├── app.js  comum.js  qr.js  sw.js  styles.css  manifest.webmanifest
├── assets/      (logos e ícones)
├── data/        (os telefones das seguradoras, em JSON)
├── t/           (a página que o cliente abre pelo link)
├── a/           (a página de quem escaneia o QR)
├── c/  telefones/   (redirecionamentos)
```

### 6. Atualização automática pelo GitHub

> Substituído no servidor real pelo atualizador do Henrique (ver a nota no topo).

Com isto você **não precisa mais ser acionado** a cada correção. O código do app está num
repositório público do GitHub ([Backes10/cartao-acionar](https://github.com/Backes10/cartao-acionar)),
e a pasta `docs/` dele é o site pronto. Uma tarefa no Cron confere a cada 5 minutos se há versão
nova e, havendo, copia para o `public_html`.

**a) O script.** Vai junto com este PDF: `cartao-acionar-atualizar.sh`. Coloque-o na pasta do
usuário dono do domínio, **fora** do `public_html`:

```
/home/USUARIO/cartao-acionar-atualizar.sh
```

Pelo gerenciador de arquivos do Hestia, ou por SSH, direto do repositório:

```bash
curl -fsSL https://raw.githubusercontent.com/Backes10/cartao-acionar/main/servidor/cartao-acionar-atualizar.sh \
  -o /home/USUARIO/cartao-acionar-atualizar.sh
```

Não precisa editar nada: ele descobre a pasta do site pelo usuário que o executa
(`~/web/cartao.acionarseguros.com.br/public_html`). Ele é curto e comentado. Vale a leitura.

**b) A tarefa.** **Cron → Add Cron Job**, logado como o usuário dono do domínio:

- Command: `bash /home/USUARIO/cartao-acionar-atualizar.sh`
- Minute: `*/5`, e Hour, Day, Month e Day of week: `*`

**c) Conferir.** Depois de 5 minutos:

```bash
cat /home/USUARIO/.cartao-acionar/ultima-checagem
```

Esperado: `publicado <commit>: versão v63` ou `em dia com o commit <commit>`. O histórico de
publicações fica em `/home/USUARIO/.cartao-acionar/registro.log`.

**O que ele faz e o que não faz:**

- só baixa arquivos do repositório e copia para o `public_html`. **Não executa nada** do que
  baixa, não apaga arquivo e não mexe fora dessa pasta;
- **confere antes de publicar**, e se algo estiver fora do previsto, não publica e anota o
  motivo no `registro.log`: o endereço gravado no app tem de ser
  `https://cartao.acionarseguros.com.br/`, as versões têm de bater, e só entram os tipos de
  arquivo do site (nada de `.php`, `.sh` ou outro);
- troca cada arquivo de uma vez, na mesma ordem segura do zip, e só os que mudaram;
- consulta o GitHub com uma requisição de 40 bytes. Só baixa o pacote (cerca de 1,5 MB) quando há
  versão nova.

> **Se o bash reclamar de `$'\r': command not found`,** o arquivo ganhou quebras de linha do
> Windows no caminho. Corrige com `sed -i 's/\r$//' /home/USUARIO/cartao-acionar-atualizar.sh`.
>
> **Se o usuário não puder rodar Cron**, a mesma tarefa funciona no Cron do root:
> `*/5 * * * * runuser -u USUARIO -- bash /home/USUARIO/cartao-acionar-atualizar.sh`

---

## Conferência (5 minutos)

**No navegador:**

- `https://cartao.acionarseguros.com.br/` abre o app, com cadeado e sem aviso de segurança.
- `https://cartao.acionarseguros.com.br/t/#porto-seguro` mostra os telefones da Porto Seguro.
- `https://cartao.acionarseguros.com.br/a/` mostra a página da Acionar com o botão de WhatsApp.

**No terminal:**

```bash
curl -sI https://cartao.acionarseguros.com.br/sw.js
```

Esperado: `HTTP/2 200`, `content-type` com `javascript`, e `cf-cache-status: BYPASS` ou
`DYNAMIC`. **Se aparecer `HIT`, a regra de cache do passo 4 não está valendo.**

```bash
curl -s https://cartao.acionarseguros.com.br/app.js | grep -m1 VERSAO_APP
```

Esperado: `const VERSAO_APP = 'v63';` (o número do zip).

```bash
curl -sI https://cartao.acionarseguros.com.br/data/seguradoras.json
```

Esperado: `HTTP/2 200` e `content-type: application/json`.

Tudo certo? Me avise. Eu confiro pelo celular e libero para a Acionar.

---

## Atualizações depois de instalado

**Com o passo 6 configurado, nada.** Eu publico no GitHub, e em até 5 minutos o servidor está
na versão nova. Os vendedores veem uma faixa *"Tem versão nova do app: Recarregar"* na próxima
vez que abrirem o app. Não muda nada no Cloudflare nem no Hestia, e não precisa limpar cache.

**Sem o passo 6**, cada versão chega como outro zip (`cartao-acionar-site-v64.zip` e assim
por diante), para extrair por cima, no mesmo `public_html`. **Extraia o zip, em vez de enviar
arquivo por arquivo:** o zip já vem na ordem segura (primeiro os arquivos que as páginas pedem,
depois as páginas `.html` e o `sw.js` por último).

---

## O que não fazer

- **Não instalar dentro do WordPress**, nem numa pasta do domínio principal.
- **Não proteger com senha.** Os clientes abrem `/t/` e os conhecidos abrem `/a/`, sem login.
- **Não ligar "Cache Everything", APO nem Rocket Loader para este host.**
- **Não editar arquivo do site direto no servidor.** A próxima atualização sobrescreve. Correção
  vai pelo repositório.
- **Não mudar o nome do subdomínio depois de a Acionar começar a usar.** O endereço vai
  gravado no QR das imagens enviadas, e elas não podem ser corrigidas.

## Privacidade, para constar

O servidor não recebe nenhum dado de cliente. O link do cliente é do tipo `/t/#porto-seguro`, e
o código de indicação vai em `/a/#A7K2M9`. **O que vem depois do `#` não é enviado ao servidor
pelo navegador**, então não aparece nem no log de acesso. O log guarda o de sempre: IP, data e
arquivo pedido.
