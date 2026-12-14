# Plano de Implementação — Warframe Glyph Catalog

## Estado atual

- [x] Catálogo estruturado em JSON, com histórico de códigos e prevenção contra duplicatas.
- [x] Atualização automática a partir das fontes públicas da Warframe Wiki.
- [x] Separação entre códigos promocionais temporários, Content Creator Glyphs e Community Glyphs.
- [x] Códigos temporários ativos no topo, ordenados pela data de expiração conhecida mais próxima.
- [x] Preservação dos códigos expirados no histórico.
- [x] Data da última verificação e links oficiais de resgate.
- [x] Suporte aos dez idiomas existentes.
- [x] Validação automatizada e teste real de navegador Chromium antes da publicação.

## Etapa atual — Navegação

- [x] Adicionar botão flutuante para voltar ao topo, exibido somente após rolagem.
- [x] Adicionar controles flutuantes com setas para subir à categoria anterior e descer à próxima.
- [x] Mostrar a categoria atual entre as setas e desativar os controles nos limites da lista.
- [x] Ocultar os controles quando a pesquisa deixar apenas uma categoria.
- [x] Traduzir os novos controles para os dez idiomas.
- [x] Testar a navegação por setas, o botão de retorno, pesquisa e responsividade em Chromium.
- [x] Manter as duas páginas HTML idênticas.

## Regras para próximas alterações

1. Preservar o funcionamento do catálogo, cache de imagens e resgate oficial.
2. Não remover códigos automaticamente; mover códigos expirados para o histórico.
3. Não publicar dados se a extração da fonte estiver incompleta ou suspeita.
4. Manter o GitHub Pages gratuito e sem dependências de serviços pagos.
5. Repetir os testes de navegador e validação antes de mesclar mudanças na página.

## Próximas melhorias

Nenhuma outra mudança de interface foi priorizada ainda. Novas ideias serão adicionadas aqui antes de entrar em implementação.
