# Cartão Acionar: instalação no servidor da Acionar (Hestia CP + Cloudflare)

- **Para:** Henrique, que administra o servidor
- **De:** Jorge Backes
- **Versão do pacote:** está no nome do zip (`cartao-acionar-site-v63.zip` = versão 63)

---

## O que é, em uma frase

Um site **estático**: HTML, CSS, JavaScript, JSON e PNG, cerca de 1 MB ao todo. **Não usa PHP,
banco de dados, e-mail nem cron.** O servidor só entrega arquivos. Nenhum dado de cliente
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

Cada versão nova chega como outro zip (`cartao-acionar-site-v64.zip` e assim por diante).
Para publicar, **extraia por cima, no mesmo `public_html`**, substituindo os arquivos. Não muda
nada no Cloudflare nem no Hestia, e não precisa limpar cache. Os vendedores veem uma faixa
"Tem versão nova do app: Recarregar" na próxima vez que abrirem.

**Extraia o zip, em vez de enviar arquivo por arquivo.** O site continua no ar durante a troca,
e o zip já vem na ordem segura: primeiro os arquivos que as páginas pedem, depois as páginas
(`.html`) e o `sw.js` por último. Se precisar mandar arquivos soltos por FTP, siga a mesma
ordem.

Correção de telefone de seguradora costuma ser um arquivo só: `data/seguradoras.json`.

**Se preferir não ser acionado a cada atualização:** crie uma conta FTP restrita a este
domínio (Edit do domínio → *Additional FTP accounts*, apontando para `public_html`) e me passe
o acesso. Eu mesmo publico, e ela não alcança o WordPress nem nada além desta pasta.

---

## O que não fazer

- **Não instalar dentro do WordPress**, nem numa pasta do domínio principal.
- **Não proteger com senha.** Os clientes abrem `/t/` e os conhecidos abrem `/a/`, sem login.
- **Não ligar "Cache Everything", APO nem Rocket Loader para este host.**
- **Não mudar o nome do subdomínio depois de a Acionar começar a usar.** O endereço vai
  gravado no QR das imagens enviadas, e elas não podem ser corrigidas.

## Privacidade, para constar

O servidor não recebe nenhum dado de cliente. O link do cliente é do tipo `/t/#porto-seguro`, e
o código de indicação vai em `/a/#A7K2M9`. **O que vem depois do `#` não é enviado ao servidor
pelo navegador**, então não aparece nem no log de acesso. O log guarda o de sempre: IP, data e
arquivo pedido.
