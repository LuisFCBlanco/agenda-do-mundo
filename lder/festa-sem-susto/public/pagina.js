(function () {
  var cfg = window.FESTA || {};
  // Botão de compra: vai para o checkout quando o link existir.
  var botao = document.getElementById("checkout");
  if (botao && cfg.checkout) botao.href = cfg.checkout;

  // Pixel da Meta: só carrega depois do "Aceitar" (LGPD: cookie de anúncio precisa de consentimento).
  var aviso = document.getElementById("aviso-cookies");
  var CHAVE = "festa-cookies";
  function carregarPixel() {
    if (!cfg.pixel || window.fbq) return;
    !function(f,b,e,v,n,t,s){if(f.fbq)return;n=f.fbq=function(){n.callMethod?
    n.callMethod.apply(n,arguments):n.queue.push(arguments)};if(!f._fbq)f._fbq=n;
    n.push=n;n.loaded=!0;n.version='2.0';n.queue=[];t=b.createElement(e);t.async=!0;
    t.src=v;b.head.appendChild(t)}(window,
    document,'script','https://connect.facebook.net/en_US/fbevents.js');
    fbq('init', cfg.pixel);
    fbq('track', 'PageView');
    if (botao) botao.addEventListener("click", function () { fbq('track', 'InitiateCheckout'); });
  }
  function escolher(valor) {
    try { localStorage.setItem(CHAVE, valor); } catch (e) {}
    aviso.hidden = true;
    if (valor === "sim") carregarPixel();
    else if (window.fbq) location.reload(); // recusou depois de aceitar: recarrega sem o Pixel
  }
  var salvo = null;
  try { salvo = localStorage.getItem(CHAVE); } catch (e) {}
  if (cfg.pixel) {
    if (salvo === "sim") carregarPixel();
    else if (salvo !== "nao") aviso.hidden = false;
  }
  document.getElementById("aceitar").addEventListener("click", function () { escolher("sim"); });
  document.getElementById("recusar").addEventListener("click", function () { escolher("nao"); });
  var abrir = document.getElementById("abrir-cookies");
  if (abrir) abrir.addEventListener("click", function () { aviso.hidden = false; });
})();
