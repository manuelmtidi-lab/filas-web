<div align="center">

<img src="static/icons/icon-192.png" width="96" alt="Logótipo do sistema de filas">

# Sistema de Gestão de Filas e Atendimento

**Peça a senha, acompanhe a fila e seja chamado.**

Estudo de caso: emissão do Bilhete de Identidade numa Repartição de Identificação Civil e Criminal. Projecto da Prova de Aptidão Profissional (Informática de Gestão, ITCL, 2026/2027).

![Django](https://img.shields.io/badge/Django-6.1-092E20?logo=django&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)
![HTMX](https://img.shields.io/badge/HTMX-ligeiro-3366CC)
![Tailwind](https://img.shields.io/badge/Tailwind-4-06B6D4?logo=tailwindcss&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![PWA](https://img.shields.io/badge/PWA-instalável-5A0FC8)

[Funcionalidades](#funcionalidades) · [Páginas](#páginas) · [Instalação](#instalação) · [Comandos](#comandos-de-gestão) · [Simulação](#simulação-antes-e-depois) · [Limitações](#limitações)

</div>

---

## Porquê

Nas repartições de identificação, o atendimento manual provoca filas longas, tempos de espera imprevisíveis e dificuldade em atender com prioridade idosos, grávidas e pessoas com deficiência. Este sistema organiza a fila com senhas digitais, chama os utentes num painel e usa os dados do atendimento para estimar o tempo de espera e prever os períodos de maior afluência.

> Os dados de demonstração e de simulação são inventados. Não se guardam nomes nem números de documentos nas senhas.

## Ciclo de uma senha

```mermaid
flowchart LR
    A[Emitir senha<br/>conta ou terminal] --> B[Em espera]
    B --> C[Chamada<br/>painel, voz e email]
    C --> D[Em atendimento]
    D --> E[Concluída]
    C -.não aparece.-> F[Ausente]
```

## Funcionalidades

**Fila e atendimento**
- Senhas digitais (B001 para as normais, P001 para as prioritárias), com numeração diária
- Ordem de chegada com **prioridade e alternância** (parâmetro `alternancia`: depois de N prioritárias seguidas, chama-se uma normal)
- Chamada justa entre serviços: primeiro a senha que espera há mais tempo
- Terminal do balcão: chamar, repetir, marcar ausente, iniciar e concluir
- Estimativa do tempo de espera por **média móvel** dos últimos atendimentos

**Utentes**
- Conta própria, com documento de identificação à escolha (certidão, cédula, BI, passaporte ou outro)
- Confirmação do email por link assinado
- Pedido de senha à distância (horário de atendimento, uma senha activa, no máximo duas por dia)
- Avisos por email: senha emitida, faltam poucas pessoas e chamada
- Pedido de prioridade, validado por um funcionário no balcão (365 dias; 270 no caso de gravidez)

**Terminal da sala de espera**
- Emissão de senha sem conta, com limite de pedidos por endereço IP (parâmetro `limite_terminal`)
- A prioridade escolhida no terminal fica "por confirmar" e o funcionário confirma-a no balcão

**Painel de chamada**
- Ecrã para a sala, com actualização automática, sinal sonoro e voz em português (precisa de um toque no ecrã para activar o som)

**Supervisão**
- Indicadores e gráficos (afluência, tempos de espera, prioritários contra normais)
- Relatório de prioridade em PDF e CSV, sem nomes nem números de documentos
- Modo fora de horário, ligado só pelo Administrador, com registo da mudança
- Histórico de actividade (quem fez o quê e quando)

## Perfis

| Perfil | Pode |
|---|---|
| **Administrador** | Tudo, incluindo o modo fora de horário e o `/admin/` |
| **Supervisor** | Indicadores, relatórios e atendimento |
| **Funcionário** | Atender no balcão e validar pedidos de prioridade |
| **Utente** | Conta própria: pedir senha, acompanhar a fila e pedir prioridade |

Os três primeiros perfis são grupos do Django, criados por migração. Os utentes têm conta própria, fora destes grupos.

## Páginas

| Endereço | Quem usa | Para quê |
|---|---|---|
| `/` | Todos | Página inicial (sem sessão) ou painel principal (com sessão) |
| `/ajuda/` | Todos | Como usar o sistema e contactos |
| `/utente/registo/` | Utente | Criar conta |
| `/utente/` | Utente | Pedir senha, acompanhar e pedir prioridade |
| `/emitir/` | Terminal da sala | Tirar senha sem conta |
| `/painel/` | Ecrã da sala | Painel de chamada |
| `/balcoes/` e `/balcao/<n>/` | Funcionário | Terminal do balcão |
| `/prioridades/` | Funcionário | Validar pedidos de prioridade |
| `/supervisor/` | Supervisor | Indicadores e gráficos |
| `/supervisor/prioridade/` | Supervisor | Relatório de prioridade (PDF e CSV) |

## Stack

Django 6.1 · PostgreSQL 17 · django-allauth · HTMX · Tailwind 4 · Chart.js · ReportLab · Docker Compose

## Instalação

Precisas de [Docker](https://docs.docker.com/engine/install/) com Compose.

    git clone https://github.com/manuelmtidi-lab/filas-web.git
    cd filas-web
    cp .env.example .env                                          # 1. preenche os valores
    docker compose up -d                                          # 2. arranca db, web e tailwind
    docker compose exec web python manage.py migrate              # 3. cria as tabelas e os perfis
    docker compose exec web python manage.py preparar_base        # 4. serviço, balcões e parâmetros
    docker compose exec web python manage.py createsuperuser      # 5. o teu utilizador

Abre **http://localhost:8001**.

> Nunca uses `docker compose down -v`: apaga a base de dados.

Testes:

    docker compose exec web python manage.py test filas

### Mostrar noutro aparelho da rede local

1. Descobre o IP do computador: `ip -4 addr show | grep "inet "`
2. No `.env`, acrescenta o IP a `ALLOWED_HOSTS` e define `SITE_URL`, por exemplo `SITE_URL=http://192.168.1.158:8001` (os links dos emails passam a funcionar no telemóvel)
3. `docker compose up -d --force-recreate web`

### Variáveis do `.env` mais importantes

| Variável | Para quê |
|---|---|
| `SECRET_KEY` | Chave do Django |
| `BI_HMAC_KEY` | Chave dos documentos cifrados. Define-a uma vez e **não a mudes** |
| `ALLOWED_HOSTS` | Endereços permitidos, separados por vírgulas |
| `SITE_URL` | Endereço usado nos links dos emails |
| `CONTACTO_EMAIL`, `CONTACTO_TELEFONE`, `CONTACTO_HORARIO` | Contactos na página inicial (se vazios, não aparecem) |
| `EMAIL_BACKEND` e `EMAIL_*` | SMTP real. Por omissão, os emails saem para a consola |
| `SEGURANCA_HTTPS` | Ligar só atrás de HTTPS, e confirmar com `python manage.py check --deploy` |

## Comandos de gestão

| Comando | O que faz |
|---|---|
| `preparar_base` | Cria o serviço, os balcões e os parâmetros iniciais (pode correr-se várias vezes) |
| `criar_contas` | Cria uma conta para cada perfil (Administrador, Supervisor, Funcionário) |
| `simular` | Gera dias de atendimento antes e depois e imprime o relatório (`--so-relatorio`, `--limpar`) |

Corre-se com `docker compose exec web python manage.py <comando>`.

## Simulação antes e depois

O comando `simular` cria dois serviços de simulação (A, processo manual com uma fila por posto, e D, com o sistema) e compara os tempos médios de espera. Imprime se as três hipóteses do trabalho se confirmam em ambiente de teste:

- **H1**: a espera média diminui pelo menos 30%
- **H2**: os prioritários esperam menos do que os restantes
- **H3**: a média móvel estima a espera com erro até 15 minutos

Os resultados dependem dos pressupostos do modelo (utentes por dia, número de postos, duração do atendimento). Valem para a simulação, não para uma repartição real.

## Cópias de segurança

A base de dados tem uma cópia diária (RNF07). Os scripts correm no computador, fora dos contentores, e guardam em `backups/` (pasta fora do Git, porque contém dados pessoais):

    scripts/backup.sh                       # cria uma cópia comprimida e apaga as com mais de 14 dias
    scripts/verificar_backup.sh             # prova que a cópia mais recente se restaura (numa base temporária)
    scripts/restaurar.sh backups/<ficheiro> # substitui os dados actuais (guarda antes uma cópia do estado actual)

Agendar todos os dias às 15:30, depois do fecho:

    ( crontab -l 2>/dev/null | grep -v 'scripts/backup.sh'; echo "30 15 * * * $PWD/scripts/backup.sh >> $PWD/backups/backup.log 2>&1" ) | crontab -

A cópia só corre se o computador estiver ligado a essa hora. Numa repartição real, o agendamento deve estar num servidor sempre ligado, com a cópia guardada também noutro local e cifrada.

## Privacidade

- A senha não guarda nome nem número de documento
- O número do documento do utente é guardado só como HMAC (cifra irreversível) e serve para conferir a identidade
- A prioridade guarda apenas a categoria, quem a validou e a validade; o documento nunca é guardado
- Os avisos por email só levam o código da senha, o serviço e o balcão
- Para demonstrações, usa só dados inventados (Lei n.º 22/11, Protecção de Dados Pessoais, Angola)

## Limitações

- Protótipo: corre com `runserver`. Uma utilização real pede Gunicorn, HTTPS e cópias de segurança agendadas
- Os emails saem para a consola até configurares SMTP no `.env`
- O número do documento é conferido contra o guardado, mas o sistema não verifica se o documento é autêntico: isso depende do funcionário
- Os avisos "faltam N pessoas" são uma aproximação (não consideram a alternância)
- A voz do painel depende do aparelho ter uma voz em português instalada

## Autores

Turma CTI, Curso de Informática de Gestão, Instituto Técnico Comercial de Luanda, sob a orientação do Professor Eugénio Monteiro.
