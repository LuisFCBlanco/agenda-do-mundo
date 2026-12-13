# Festa sem Susto: página de vendas

Página estática na Cloudflare, no mesmo esquema do link pessoal da Agenda do Mundo.

- `public/index.html`: a página (mesmo texto do canvas), com aviso de cookies e link da política.
- `public/privacidade.html`: política de privacidade (LGPD).
- `public/config.js`: link do checkout da Hotmart e ID do Pixel da Meta.
- Publicar: Actions > "Página do Festa sem Susto" > Run workflow. A publicação trava sozinha se faltar autor, @, e-mail ou o link do checkout.

O Pixel só carrega depois que o visitante clica em Aceitar no aviso. O PDF do e-book nunca entra aqui: este repositório é público e a entrega fica com a Hotmart.
