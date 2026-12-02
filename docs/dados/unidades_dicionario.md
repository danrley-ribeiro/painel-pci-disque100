# Dicionário de dados: esquema `unidades`

Gerado pelo pipeline; não edite à mão (as descrições ficam em `pipeline/fontes/unidades/gold.py`).

Base `data/database/grupo3.duckdb` (montada) ou `data/database/fontes/fonte_unidades.duckdb`. Município = `cod_ibge` (7 dígitos). Fonte: portal da Polícia Científica de SC.

| Tabela | Tipo | Linhas | Chave | Descrição |
| :--- | :--- | ---: | :--- | :--- |
| `unidades.pci_servicos` | tabela | 172 |  | Serviços de cada unidade da PCI-SC: endereço, telefone e horário |
| `unidades.pci_unidades` | tabela | 30 | slug | Unidades da Polícia Científica de SC, com município, coordenada e contato |
| `unidades.recursos` | tabela | 1 | recurso | Recursos coletados pela fonte unidades e periodicidade |
| `unidades.v_frescor` | visão |  |  | Frescor de cada recurso: última coleta, última mudança, vencimento pela periodicidade |

## `unidades.pci_servicos`

Serviços de cada unidade da PCI-SC: endereço, telefone e horário

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `slug` | VARCHAR | Unidade (junção com pci_unidades) |
| `servico` | VARCHAR | identificacao, medicina_legal ou criminalistica |
| `rotulo` | VARCHAR | Nome do bloco como aparece no portal |
| `endereco` | VARCHAR | Endereço do serviço |
| `bairro` | VARCHAR | Bairro |
| `cep` | VARCHAR | CEP |
| `telefone` | VARCHAR | Primeiro telefone do bloco |
| `telefones` | VARCHAR | Todos os telefones do bloco |
| `horario` | VARCHAR | Horário de atendimento |
| `lat_mapa` | DOUBLE | Latitude do mapa do bloco |
| `lon_mapa` | DOUBLE | Longitude do mapa do bloco |

## `unidades.pci_unidades`

Unidades da Polícia Científica de SC, com município, coordenada e contato

Chave: `slug`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `slug` | VARCHAR | Identificador da unidade no portal (chave) |
| `sigla` | VARCHAR | Sigla oficial (ex.: PCI/SCRI/NRARA) |
| `nome` | VARCHAR | Nome da unidade como aparece no portal |
| `tipo` | VARCHAR | Superintendência Regional ou Núcleo Regional |
| `municipio` | VARCHAR | Município da unidade |
| `cod_ibge` | VARCHAR | Código IBGE do município da unidade (junção com geo.dim_municipios) |
| `origem_municipio` | VARCHAR | referencia (conferido no TOML) ou nome_da_pagina (unidade nova, conferir) |
| `superintendencia` | VARCHAR | Município da Superintendência Regional à qual a unidade responde |
| `vinculacao` | VARCHAR | Texto do vínculo como aparece no portal |
| `responsavel` | VARCHAR | Perito regional ou superintendente responsável |
| `email` | VARCHAR | E-mail da unidade |
| `lat` | DOUBLE | Latitude usada no projeto |
| `lon` | DOUBLE | Longitude usada no projeto |
| `origem_coordenada` | VARCHAR | mapa_da_pagina (do portal) ou referencia (TOML, quando a página não tem mapa) |
| `lat_mapa` | DOUBLE | Latitude do mapa da página |
| `lon_mapa` | DOUBLE | Longitude do mapa da página |
| `lat_referencia` | DOUBLE | Latitude da referência do TOML |
| `lon_referencia` | DOUBLE | Longitude da referência do TOML |
| `divergencia_referencia_km` | DOUBLE | Distância entre a coordenada do mapa e a da referência (km) |
| `conferir_coordenada` | BOOLEAN | Divergência acima do limite do TOML ou unidade sem coordenada |
| `rodovia_principal` | VARCHAR | Rodovia de acesso (referência da dupla) |
| `na_lista_do_portal` | BOOLEAN | A unidade aparece na lista de unidades do portal |
| `url_oficial` | VARCHAR | Página da unidade no portal da PCI-SC |

## `unidades.recursos`

Recursos coletados pela fonte unidades e periodicidade

Chave: `recurso`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `recurso` | VARCHAR | Nome do recurso |
| `descricao` | VARCHAR | O que é |
| `periodicidade` | VARCHAR | Nome da periodicidade (ou personalizada, se veio de ttl_horas) |
| `ttl_horas` | DOUBLE | Validade da coleta (h); 0 = a cada execução |

## `unidades.v_frescor`

Frescor de cada recurso: última coleta, última mudança, vencimento pela periodicidade

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `recurso` | VARCHAR |  |
| `descricao` | VARCHAR |  |
| `periodicidade` | VARCHAR |  |
| `ttl_horas` | DOUBLE |  |
| `ultima_coleta` | TIMESTAMP WITH TIME ZONE |  |
| `ultima_mudanca` | TIMESTAMP WITH TIME ZONE |  |
| `idade_horas` | DOUBLE |  |
| `vence_em` | TIMESTAMP WITH TIME ZONE |  |
| `situacao` | VARCHAR |  |
| `hash_atual` | VARCHAR |  |
