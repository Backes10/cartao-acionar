/* Service worker do Cartão Acionar.
 *
 * Duas exigências que brigam entre si:
 *   - abrir na hora e funcionar sem sinal (o sinistro não espera 4G);
 *   - receber correção publicada, senão o aparelho fica preso numa versão velha.
 *
 * A primeira versão só resolvia a primeira: cache-first com versão fixa. Deploy
 * novo no ar e o celular continuava servindo o app antigo, para sempre.
 *
 * Agora:
 *   - cada versão tem um cache próprio, preenchido inteiro na instalação. A
 *     casca sai sempre dele: abre na hora e funciona sem sinal. A correção
 *     chega como versão nova, que o app descobre perguntando pelo sw.js.
 *   - dados (os JSON): rede primeiro. Telefone de seguradora não pode atrasar.
 *   - a troca só acontece quando o vendedor toca em "Recarregar" no aviso. Sem
 *     isso o app trocaria de versão no meio de um cartão sendo preenchido.
 *
 * MEXEU EM QUALQUER ARQUIVO DA CASCA? Suba o número do VERSAO abaixo.
 */

const VERSAO = 'acionar-v65';

// A casca sem a qual o app não abre. Ou vem inteira, ou a versão nova não
// se instala e a anterior continua (ver o install).
const CASCA = [
  '.',
  'index.html',
  'styles.css?v=v65',
  'comum.js?v=v65',
  'qr.js?v=v65',
  'app.js?v=v65'
];

// Bom ter, mas não vale perder a versão nova por eles.
const EXTRAS = [
  'manifest.webmanifest',
  'assets/logo-acionar.png',
  'assets/icone-192.png',
  'assets/icone-512.png'
];

const DADOS = ['data/produtos.json', 'data/seguradoras.json', 'data/campanhas.json'];

self.addEventListener('install', (evento) => {
  /* A casca vem INTEIRA, ou a versão nova não se instala.
   *
   *  Antes valia o que viesse (allSettled): faltando o app.js, a versão nova se
   *  instalava assim mesmo e, ativada, pedia à rede um arquivo que não tinha.
   *  Desde que o servidor pede senha isso deixou de ser teórico: o navegador
   *  esquece a senha quando é fechado, o servidor responde 401 para a casca, e
   *  a versão nova sairia sem o próprio JavaScript. Agora a instalação falha,
   *  a versão anterior segue funcionando, e o app avisa que precisa da senha
   *  (ver pedirSenha em app.js). Ícones, manifest e dados continuam opcionais.
   *
   *  `cache: 'reload'` ignora o cache HTTP do navegador: sem ele o cache novo
   *  podia nascer com arquivos da versão anterior (aconteceu na v39). */
  const buscar = (cache, url) => cache.add(new Request(url, { cache: 'reload' }));
  evento.waitUntil(
    caches.open(VERSAO)
      .then((cache) => Promise.all(CASCA.map((url) => buscar(cache, url)))
        .then(() => Promise.allSettled([...EXTRAS, ...DADOS].map((url) => buscar(cache, url)))))
      // Não deixa para trás um cache pela metade com o nome da versão.
      .catch((erro) => caches.delete(VERSAO).then(() => { throw erro; }))
  );
  // Sem skipWaiting aqui de propósito: quem decide a troca é a página, no
  // aviso de atualização. Trocar sozinho deixaria HTML novo rodando JS velho.
});

self.addEventListener('message', (evento) => {
  if (evento.data && evento.data.tipo === 'ASSUMIR_AGORA') self.skipWaiting();
});

self.addEventListener('activate', (evento) => {
  evento.waitUntil(
    caches.keys()
      .then((chaves) => Promise.all(chaves.filter((c) => c !== VERSAO).map((c) => caches.delete(c))))
      .then(() => self.clients.claim())
  );
});

function guardar(requisicao, resposta) {
  if (!resposta || !resposta.ok || resposta.type !== 'basic') return;
  const copia = resposta.clone();
  caches.open(VERSAO).then((cache) => cache.put(requisicao, copia));
}

self.addEventListener('fetch', (evento) => {
  const requisicao = evento.request;
  if (requisicao.method !== 'GET') return;

  const url = new URL(requisicao.url);
  if (url.origin !== self.location.origin) return;

  // "Digitar a senha" (pedirSenha, em app.js): esta navegação TEM de chegar ao
  // servidor, que é quem pede a senha. Respondida do cache, o navegador nunca
  // perguntaria nada, e o app continuaria sem conseguir baixar a versão nova.
  if (requisicao.mode === 'navigate' && url.searchParams.has('entrar')) return;

  // Dados: rede primeiro, cache como rede de segurança.
  if (url.pathname.includes('/data/')) {
    evento.respondWith(
      fetch(requisicao)
        .then((resposta) => {
          guardar(requisicao, resposta);
          return resposta;
        })
        .catch(() => caches.match(requisicao).then((c) => c || Promise.reject(new Error('sem cache'))))
    );
    return;
  }

  // Casca: do cache, e só da rede o que ainda não está nele.
  //
  // Dentro de uma versão, a casca não muda: cada publicação sobe a VERSAO (o
  // build.py recusa publicar sem isso), e a versão nova chega pelo install,
  // inteira, num cache próprio. Por isso não há mais revalidação por trás,
  // que existiu até a v64. Ela guardava o HTML da versão seguinte no cache da
  // anterior, e bastava faltar o JavaScript correspondente (sem rede, ou com
  // o servidor pedindo a senha) para o app abrir HTML novo sem o JS dele.
  //
  // O build carimba a versão nos endereços ("app.js?v=v65"). Carimbado, só
  // serve o endereço exato. Sem carimbo, a busca ignora a query, para o "."
  // da instalação atender "/?algo". Fora do cache vai à rede, e a resposta
  // fica guardada: são as páginas t/ e a/ e os logos das seguradoras.
  const carimbado = url.searchParams.has('v');
  evento.respondWith(
    caches.match(requisicao, { ignoreSearch: !carimbado }).then((emCache) => {
      if (emCache) return emCache;
      return fetch(new Request(requisicao.url, { cache: 'reload' }))
        .then((resposta) => {
          guardar(requisicao, resposta);
          return resposta;
        })
        // Sem rede: o mesmo arquivo de outro carimbo, e por último a casca.
        .catch(() => caches.match(requisicao, { ignoreSearch: true })
          .then((c) => c || caches.match('index.html')));
    })
  );
});
