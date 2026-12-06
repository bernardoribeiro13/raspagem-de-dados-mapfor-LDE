# Raspagem de dados MapFor LDE

Coleta de dados sobre a formação de professores e os cursos de licenciatura no Piauí, no total do estado e por município.

Os dados vêm do MapFor, do LDE (Laboratório de Dados Educacionais), pela API do SimCAQ: `https://simcaq.c3sl.ufpr.br/api/v1`.

## Sobre o projeto

Esta coleta faz parte de um projeto de repositório de dados educacionais do estado do Piauí. Por isso, o código busca somente dados do Piauí.

- **Site do projeto:** https://opepi.pi.gov.br
- **Autoria:** bolsista de Iniciação Científica (IC), acadêmico de Computação.

## O que é coletado

| Nº | Bloco | Anos |
|---|---|---|
| 1 | Nível de formação docente | 2012 a 2020 |
| 2 | Formação em licenciatura | 2012 a 2020 |
| 3 | Formação em pós-graduação | 2012 a 2020 |
| 4 | Adequação da formação docente por disciplina ministrada | 2012 a 2020 |
| 5 | Demanda de docências de professores com formação adequada | 2012 a 2020 |
| 6 | Oferta de cursos de licenciatura | 2012 a 2019 |
| 7 | Concluintes por ano em cursos de licenciatura | 2012 a 2019 |
| 8 | Matrículas em cursos de licenciatura | 2012 a 2019 |
| 9 | Matrículas em cursos de licenciatura - Ingresso (situação dos ingressos no ano) | 2012 a 2019 |
| 10 | Situação dos estudantes em cursos de licenciatura no ano | 2012 a 2019 |

Cada bloco é coletado sem filtro extra (`dados_gerais.json`) e depois com um filtro por vez:

| Blocos | Filtros |
|---|---|
| 1, 3 e 4 | `adm_dependency`, `location`, `education_level_mod` |
| 2 | os mesmos e `contract_type` |
| 5 | `contract_type` |
| 6 a 10 | `upper_adm_dependency`, `upper_education_mod`, `academic_organization` |

No bloco 5, os filtros do ensino superior ficaram de fora porque a API os ignora e devolve sempre o total.

## Como rodar

1. No GitHub, abra a aba **Actions**.
2. Escolha **Coletar dados MapFor** e clique em **Run workflow**.
3. Escolha um bloco, ou deixe `todos`, e confirme.

A coleta só começa por esse botão. A coleta completa faz cerca de 2.850 chamadas à API, e os dados são salvos no repositório ao fim de cada bloco.

Se der erro ou o tempo acabar, rode de novo sem marcar **Coletar de novo o que já existe**. O que já foi salvo no repositório é pulado.

Se o envio for recusado por permissão, vá em **Settings > Actions > General > Workflow permissions** e marque **Read and write permissions**.

## Onde ficam os dados

```
dados/
  <bloco>/
    range_2012_2020/          (ou range_2012_2019)
      estado/
        dados_gerais.json
        adm_dependency_1.json
      municipios/
        dados_gerais.json
        adm_dependency_1.json
logs/
municipios_piaui.json         224 municípios, com nome e código
```

Os arquivos do estado e dos municípios têm o mesmo formato, `{"result": [ ... ]}`, com uma linha por item e o ano em `year`. Nos municípios, cada linha traz também `city_id` (código do município) e `city_name`.

- Um arquivo com `{"result":[]}` quer dizer que a API respondeu sem dados para aquele filtro.
- Alguns arquivos de municípios podem ter também `sem_municipio`: linhas que a API devolveu sem dizer a cidade.
- Às vezes a API manda, junto com o ano pedido, linhas de outros anos com tudo zerado. Essas linhas são descartadas e anotadas no log completo.
- A API pode trazer `"name": "Brasil"` nas linhas, mas o filtro pedido é sempre o Piauí.
- Nem todo município tem dados de matrícula em licenciatura.

## Logs

Cada execução cria dois arquivos em `logs/`:

- `log_completo_<data>.txt`: tudo o que foi feito.
- `log_erros_<data>.txt`: só avisos e erros. Se estiver vazio, nada deu errado.

| Mensagem | O que quer dizer |
|---|---|
| `Tentativa ... falhou` | um pedido falhou; são até 4 tentativas |
| `FALHA` / `FICOU FALTANDO` | o arquivo não foi coletado; rode de novo |
| `LINHAS SEM MUNICÍPIO` | linhas guardadas em `sem_municipio` |
| `pedi 2012 e veio 2013 com valores` | a API mandou um ano errado com números; o arquivo não é salvo |
| `CIDADES FORA DA LISTA` | veio um código que não está em `municipios_piaui.json` |
| `TEMPO ESGOTADO` | passou de 5 horas; rode de novo para continuar |
| `PAREI` | 5 arquivos seguidos falharam; a API deve estar fora do ar |

## Por que um ano por vez

Para os municípios, o código pede todas as cidades em uma chamada (dimensão `city`), um ano por vez. Em teste, pedir vários anos juntos fez a API perder linhas em alguns endpoints. O estado segue o mesmo método para manter o formato parecido.
