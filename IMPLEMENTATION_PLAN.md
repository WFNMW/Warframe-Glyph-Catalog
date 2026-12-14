# Plano de Implementação — Warframe Glyph Catalog

## Estado atual

- [x] Catálogo estruturado em JSON, com histórico de códigos e prevenção contra duplicatas.
- [x] Atualização automática a partir das fontes públicas da Warframe Wiki.
- [x] Separação entre códigos promocionais temporários, permanentes, Content Creator Glyphs e Community Glyphs.
- [x] Códigos promocionais sem prazo de expiração confirmado classificados como permanentes e exibidos logo após os temporários.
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

## Etapa atual — Reorganização do cabeçalho e controles

- [x] Mover o contador de glyphs e a data da última verificação para abaixo dos botões do cabeçalho.
- [x] Posicionar as setas de categoria ao lado do seletor de idioma, dentro da barra fixa de controles.
- [x] Trocar as setas circulares por botões quadrados com cantos arredondados, seguindo o estilo visual do catálogo.
- [x] Manter a pesquisa em uma linha própria no celular e o idioma + navegação de categorias lado a lado na segunda linha.
- [x] Garantir que os controles caibam em larguras de 320px, sem rolagem horizontal.
- [x] Ampliar o teste Chromium para validar posições, alinhamento, formato dos botões e os dez idiomas.
- [x] Manter as duas páginas HTML idênticas.

## Etapa atual — Navegação visual mais compacta

- [x] Remover o rótulo visual da categoria entre as setas, deixando apenas os dois botões lado a lado.
- [x] Preservar o nome da categoria como anúncio acessível para leitores de tela, sem ocupar espaço visual.
- [x] Atualizar o teste Chromium para confirmar que o rótulo não ocupa espaço e que somente as duas setas ficam visíveis.
- [x] Preservar navegação, limites desabilitados, pesquisa, dez idiomas e layout móvel.
- [x] Garantir que as duas setas permaneçam alinhadas ao extremo direito interno da barra flutuante em desktop e celular.
- [x] Manter essa posição consistente também nos idiomas com direção de texto RTL.
- [x] Manter as duas páginas HTML idênticas.

## Etapa atual — Tamanho dos glifos

- [x] Adicionar seletor flutuante pequeno / médio / grande acima do botão de voltar ao topo.
- [x] Fazer o tamanho ajustar a arte dos glifos, a densidade de cartões e os espaçamentos do catálogo.
- [x] Manter o modo médio como padrão para preservar a aparência existente.
- [x] Salvar a preferência localmente para que o tamanho escolhido continue após recarregar.
- [x] Manter imagens oficiais proporcionais, sem cortes ou esticamento.
- [x] Adaptar os três tamanhos a celulares de 375px e 320px sem rolagem horizontal.
- [x] Traduzir os rótulos acessíveis para os dez idiomas.
- [x] Testar posição do seletor, persistência, imagens e responsividade em Chromium.
- [x] Manter as duas páginas HTML idênticas.

- [x] Reorganizar o seletor de tamanho dos glifos em uma coluna vertical, acima do botão de voltar ao topo.
- [x] Substituir as letras S / M / L por ícones vetoriais no estilo de visualização do Windows Explorer: grade de ícones pequenos, grade média e ícone grande.
- [x] Preservar os rótulos acessíveis, dicas (title), estado selecionado e persistência da preferência.
- [x] Manter os controles compactos e sem sobreposição em telas móveis.
- [x] Manter as duas páginas HTML idênticas.

## Correção de validação — seletor vertical

- [x] Atualizar o limite de altura do teste Chromium para aceitar o seletor vertical de três ícones (até 112px), sem relaxar os limites de largura.
- [x] Confirmar no teste que o seletor continua mais alto do que largo, alinhado ao botão de voltar ao topo e sem sobreposição.
- [x] Preservar os testes de responsividade em desktop e celulares de 375px e 320px.

## Regras para próximas alterações

1. Preservar o funcionamento do catálogo, cache de imagens e resgate oficial.
2. Não remover códigos automaticamente; mover códigos expirados para o histórico.
3. Não publicar dados se a extração da fonte estiver incompleta ou suspeita.
4. Manter o GitHub Pages gratuito e sem dependências de serviços pagos.
5. Repetir os testes de navegador e validação antes de mesclar mudanças na página.

## Próximas melhorias

Nenhuma outra mudança de interface foi priorizada. Novas ideias serão registradas aqui antes da implementação.


## Etapa atual — Cartões mais compactos e ações verticais

- [x] Remover os links individuais de origem exibidos em cada cartão de glifo, mantendo os dados de origem no catálogo para rastreabilidade.
- [x] Organizar os botões Copy e Redeem em uma única coluna, com Copy acima de Redeem.
- [x] Preservar o status e a informação de expiração dos códigos temporários.
- [x] Manter os botões com largura total, textos traduzidos, área de toque confortável e sem quebra excessiva de palavras.
- [x] Atualizar o teste Chromium para validar a ordem vertical dos botões e a ausência de links individuais nos cartões.
- [x] Manter as duas páginas HTML idênticas.


## Manutenção — confiabilidade e publicação (2026-12-14)

- [x] Corrigir a recuperação de imagens em cache: registrar os handlers antes de atribuir `src`, remover cache quebrado e voltar ao placeholder enquanto novas fontes são tentadas.
- [x] Tornar a cópia verificável: sucesso somente após a Clipboard API resolver ou `execCommand("copy")` retornar `true`; falhas mantêm o rótulo Copy e recebem indicação visual não-success.
- [x] Reforçar a validação dos códigos: exigir formato permitido, proveniência não vazia e URLs HTTPS da Wiki oficial; nenhuma indisponibilidade temporária é usada como motivo para apagar códigos.
- [x] Confirmar a meta description existente e complementar SEO com canonical, robots e Open Graph.
- [x] Restringir o artefato do GitHub Pages ao site público: duas páginas HTML e `data/glyphs.json`; scripts, histórico, plano e workflows não são publicados.
- [x] Expandir o smoke test Chromium para simular falha de cópia e garantir que o botão não indique sucesso.
- [ ] Executar validação completa e smoke test Chromium no workflow antes do merge.
- [x] Manter as duas páginas HTML idênticas.


## Etapa 1 — testes de regressão do atualizador

- [x] Adicionar fixtures HTML da Wiki executadas offline, sem alterar os dados reais.
- [x] Cobrir extração de links de criadores e interpretação de intervalos de datas confirmadas.
- [x] Adicionar casos de regressão para links externos e caminhos que não sejam de resgate, palavras soltas, zero códigos temporários, expiração de registros ausentes, reativação, conflito entre tabelas ativa/inativa, subseção de comunidade, fonte truncada e datas impossíveis.
- [x] Executar os fixtures no workflow de validação de PR e antes da coleta/publicação automática.
- [x] Marcar temporariamente os comportamentos já conhecidos como `expectedFailure`: eles aparecem explicitamente como falhas esperadas sem deixar o pipeline vermelho; cada marcador deverá ser removido no PR que corrigir o respectivo problema.
- [x] Usar somente a biblioteca padrão do Python; nenhuma dependência adicional foi introduzida.


## Etapa 2 — publicação independente da coleta

- [x] Separar o workflow em jobs `refresh-catalog` e `publish`.
- [x] Dar ao job de coleta somente `contents: write`; retirar dele permissões de GitHub Pages e OIDC.
- [x] Dar ao job de publicação apenas `contents: read`, `pages: write` e `id-token: write`.
- [x] Fazer o job de publicação executar com `always()` quando a referência for `main`, mesmo se a coleta falhar, sem continuar quando a execução for cancelada.
- [x] Fazer a publicação buscar a versão mais recente da `main`, validar o catálogo confirmado e executar o smoke test antes de montar e publicar o artefato.
- [x] Manter a falha da coleta visível como falha do job e da execução geral; a publicação bem-sucedida não mascara a falha.
- [x] Adicionar testes estáticos do contrato do workflow: dependência, condição de fallback, permissões e separação entre coleta e publicação.
- [ ] Simular uma falha da coleta no GitHub Actions e confirmar que o job de publicação ainda publica o último catálogo válido.
- [ ] Confirmar o resultado completo da publicação pós-merge.


## Etapa 3 — coleta estrita e validação estrutural

- [x] Aceitar códigos vindos de links somente em URLs HTTPS de `warframe.com/promocode` ou `www.warframe.com/promocode`, com um único parâmetro `code`.
- [x] Não aceitar hosts externos, HTTP, caminhos diferentes, parâmetros duplicados ou células com links não confiáveis.
- [x] Ler texto simples somente da coluna `Code` de tabelas cuja estrutura foi reconhecida; rejeitar rótulos comuns como `Code`, `Creator`, `Active` e `TBD`.
- [x] Exigir as seções `Active Codes` e `Inactive Codes` e cabeçalhos de tabela com `Code`, `Type` e `Dates Active`.
- [x] Deixar de exigir que exista pelo menos um código temporário ativo; um catálogo sem temporários é um estado válido.
- [x] Comparar a quantidade extraída de Creator Glyphs com registros conhecidos: exigir pelo menos 80% do conjunto anterior e interromper quando houver adição excepcional acima de 25% (com mínimo de tolerância de 25), para revisão.
- [x] Ignorar somente a linha com data ISO impossível, emitir aviso e preservar o restante da atualização.
- [x] Expandir os testes offline e o validador com HTML estruturado, links oficiais, URLs externas, texto solto, seções/tabelas ausentes, lista truncada e datas inválidas.
- [ ] Executar os testes e validar a extração ao vivo da Wiki no GitHub Actions antes do merge.
- [ ] Confirmar que a extração real da Wiki mantém a cobertura mínima e não detecta adições suspeitas.


## Etapa 4 — expiração e reativação em UTC

- [x] Expirar automaticamente todo código temporário com data final confirmada anterior à data UTC atual, mesmo quando ele não aparece mais nas tabelas ativa ou inativa.
- [x] Não expirar registros pela ausência na Wiki quando não existe uma data final confirmada.
- [x] Tratar a data de hoje como válida durante todo o dia UTC; somente datas anteriores a hoje são consideradas vencidas.
- [x] Fazer a tabela Active Codes prevalecer sobre Inactive Codes, independentemente da ordem das seções no HTML da Wiki.
- [x] Ao encontrar um código temporário novamente ativo com indicação explícita de `Indefinite`, limpar a data final antiga e reativar o registro.
- [x] Calcular o estado efetivo dos temporários no navegador usando a data UTC, para que um status antigo não mantenha um código vencido na categoria ativa.
- [x] Atualizar o selo de status exibido nos cartões para refletir a expiração derivada da data.
- [x] Adicionar testes offline para datas de ontem/hoje/amanhã, ausência sem data, reativação e conflito entre as tabelas em ordem invertida.
- [x] Expandir o smoke test Chromium para verificar códigos vencidos, data de hoje, data futura e códigos sem data anunciada.
- [x] Manter `index.html` e `Warframe Glyph Catalog.html` idênticos.
- [x] Executar todos os testes, o smoke test Chromium e a coleta real da Wiki no workflow de PR antes do merge.
- [ ] Confirmar validação, coleta e publicação completas no workflow pós-merge.


## Etapa 5 — Community Glyphs dinâmicos e classificação global

- [x] Ler links oficiais de resgate dentro da subseção `Community Glyphs`, inclusive links em subtítulos aninhados.
- [x] Manter a lista conhecida de sete códigos comunitários como reserva quando a fonte dinâmica não os fornecer.
- [x] Exigir a presença das seções Creator Glyphs e Community Glyphs antes de aceitar a página da Wiki.
- [x] Evitar classificar códigos globais da tabela Promo Codes como criadores, mesmo quando também aparecem na lista Creator Glyphs.
- [x] Classificar códigos globais Glyph sem associação comunitária como `permanent`, mantendo códigos comunitários na sua categoria.
- [x] Remover do catálogo somente entradas que a tabela global identifica explicitamente como recompensa não-Glyph e registrar os nomes removidos no evento de histórico.
- [x] Preservar as fontes oficiais dos códigos dinâmicos e a fonte de reserva dos sete códigos comunitários conhecidos.
- [x] Adicionar testes para links comunitários em subtítulos aninhados, fallback estático, SPECIALEFFECT, Golden, CARRYTHEFIRE e remoção de Parvos como recompensa Decoration.
- [x] Expandir o validador para garantir que links de Community Glyphs não sejam confundidos com links de Creator Glyphs.
- [x] Executar os testes offline, smoke test Chromium, validação do catálogo e coleta real da Wiki no workflow de PR.
- [x] Confirmar que o número de registros, as categorias e o histórico após a coleta real refletem apenas códigos Glyph.
- [x] Confirmar o deploy completo após o merge.


## Ajuste de validação — sequência dinâmica das categorias

- [x] Atualizar o smoke test para derivar a ordem das categorias a partir dos registros presentes no catálogo.
- [x] Incluir `Permanent Promo Codes` para códigos globais sem prazo de expiração, mantendo a seção após os temporários.
- [x] Não exigir a categoria de expirados quando ela estiver vazia, preservando o comportamento da interface que oculta categorias sem registros.
- [x] Verificar as setas até a última categoria visível e o retorno para a categoria anterior.


## Complemento da Etapa 5 — leitura dos códigos comunitários no conteúdo da Wiki

- [ ] Extrair nomes comunitários a partir de texto da Wiki sem URL oficial de resgate. A tentativa foi desativada porque o HTML também contém fragmentos de template, prosa e valores que se parecem com códigos.
- [x] Manter a validação estrita dos links oficiais: somente URLs HTTPS de resgate válidas podem verificar dinamicamente um código; texto livre não é promovido a registro.
- [x] Atualizar `lastVerifiedAt` e registrar a Wiki como fonte quando um código comunitário é encontrado por link oficial de resgate validado.
- [x] Continuar usando os sete códigos conhecidos como fallback quando a Wiki não os listar.
- [x] Garantir que códigos também encontrados na tabela global Promo Codes permaneçam em `permanent`, e não sejam reclassificados como comunidade ou criador.
- [x] Adicionar regressões para links oficiais comunitários, preservação dos sete códigos conhecidos como fallback, rejeição de texto não estruturado e precedência da tabela global.
- [x] Identificar a estrutura inequívoca `Creator Glyphs > Community Glyphs` no HTML da Wiki e extrair somente os códigos contidos em links oficiais `warframe.com/promocode?code=...` dessa subseção.
- [x] Confirmar os dados e o deploy após o merge.


## Acessibilidade — nomes contextuais dos controles (2026-12-14)

- [x] Dar um nome acessível à busca e atualizar o nome conforme o idioma selecionado.
- [x] Dar ao botão ✕ um nome acessível traduzido para os dez idiomas.
- [x] Incluir o código do glifo no nome acessível dos botões Copy e Redeem, sem aumentar o texto visível dos cartões.
- [x] Atualizar o nome acessível do botão Copy temporariamente para anunciar a confirmação de cópia e restaurá-lo ao texto normal.
- [x] Cobrir os nomes acessíveis dos controles em todos os dez idiomas no smoke test Chromium.
- [x] Preservar o layout e manter as duas páginas HTML idênticas.

## Auditoria de Community Glyphs — conclusão (2026-12-14)

- [x] Remover os falsos registros criados pelas tentativas de extração ampla de texto da Wiki.
- [x] Preservar os sete códigos comunitários conhecidos pela lista de reserva.
- [x] Fazer o parser aceitar dinamicamente somente links oficiais de resgate validados dentro da subseção `Creator Glyphs > Community Glyphs`; ignorar links de imagens, edição, preços, outras seções e texto livre.
- [x] Confirmar o catálogo pós-correção com 305 registros: 27 temporários, 268 Creator Glyphs, 7 Community Glyphs e 3 sem classificação.
- [x] Confirmar que os falsos positivos foram removidos e registrados no histórico automático.
- [x] Verificar ao vivo os sete códigos conhecidos pela Wiki, atualizar `lastVerifiedAt` e adicionar a origem `Warframe Wiki — Glyph / Community Glyphs`.
- [x] Registrar `verifiedCommunityCodes` no histórico automático para auditar quais códigos foram efetivamente encontrados pela fonte.
- [x] Confirmar validação, Chromium e publicação após o hotfix.
- [x] Manter os sete códigos comunitários conhecidos como fallback de segurança e validar a coleta dinâmica por meio de URLs oficiais de resgate dentro da subseção identificada.


## Ações dos cartões — links Wiki e códigos expirados (2026-12-14)

- [x] Adicionar um botão Wiki abaixo de Resgatar em todos os cartões, apontando para a seção correta da Wiki conforme a categoria do registro.
- [x] Direcionar promo-codes para Active Codes ou Inactive Codes na página Promo Codes; direcionar Creator e Community Glyphs para suas seções na página Glyph.
- [x] Ocultar Copy e Resgatar para qualquer registro explicitamente expirado ou temporariamente expirado pela data UTC, mantendo Wiki.
- [x] Preservar Copy, Resgatar e Wiki nos itens ativos ou com validade não confirmada.
- [x] Cobrir destinos Wiki, ordem dos botões e ausência de Copy/Resgatar em itens expirados no smoke test Chromium.
- [x] Manter as páginas HTML idênticas e executar validação, testes e publicação completos.


## Reorganização — categorias Glifos e Itens (2026-12-14)

- [x] Manter as abas compactas Glifos / Itens logo abaixo do cabeçalho.
- [x] Manter a alternância flutuante por seta: `>` em Glifos e `<` em Itens.
- [x] Afinar o conjunto flutuante para 42px no desktop e 40px no celular.
- [x] Alinhar seta, seletor Pequeno / Médio / Grande e botão quadrado de voltar ao topo pela mesma largura e borda direita.
- [x] Aumentar a altura da seta para 68px no desktop e 64px no celular.
- [x] Manter Glifos e Itens no mesmo catálogo JSON, diferenciando registros por `catalogType: "items"`.
- [x] Extrair tipo, contexto, validade e lista de recompensas das tabelas Active Codes e Inactive Codes da Wiki.
- [x] Classificar pacotes mistos (por exemplo, Glifo + Exibidores) em Itens sem perder o nome do Glifo entre as recompensas.
- [x] Preservar os códigos expirados de itens e remover Copy / Redeem quando expirados.
- [x] Mostrar recompensas completas em uma janela de detalhes, usando o mesmo componente de cartão em Glifos e Itens.
- [x] Permitir pesquisar também por nome de recompensa e contexto.
- [ ] Executar os testes offline, validação do catálogo e smoke test Chromium em desktop e celular.
- [ ] Mesclar a PR e confirmar o deploy do GitHub Pages.
