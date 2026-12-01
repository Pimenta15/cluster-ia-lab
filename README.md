# Cluster de IA em laboratório: Proxmox + Ansible + ferramentas open source

Uma **pequena demonstração de como aplicar um cluster de IA e torná-lo administrável com poucos recursos**, usando só ferramentas open source.

**Peças da demonstração:**
- **Cluster:** Proxmox VE com 3 nós, administrado pelo navegador.
- **Instalação e configuração:** feitas só com código (instalação automática + Ansible).
- **Pipeline de IA para documentos** espalhado em contêineres LXC: OCR → classificador → LLM local, ligados por filas no RabbitMQ.
- **Observabilidade:** Prometheus e Grafana.

Para mostrar que dá para fazer com pouco, tudo cabe num único PC com Windows: os 3 nós são VMs do VirtualBox. Com servidores de verdade, os mesmos playbooks e o mesmo código valem; muda só onde o Proxmox está instalado.

*A small demonstration of how to deploy an AI cluster and keep it manageable with few resources and only open-source tools: a 3-node Proxmox VE cluster built from code (unattended install + Ansible), running a document AI pipeline (OCR → classifier → local LLM) over RabbitMQ, with Prometheus/Grafana. Here it all runs on a single Windows PC (VirtualBox VMs).*

Feito como trabalho prático da disciplina de MLOps (CIn/UFPE). A arquitetura imita um pipeline de documentos em produção, com código próprio e dados fictícios.

**Ferramentas, todas open source:** Proxmox VE, VirtualBox, Ansible, Debian, PostgreSQL, RabbitMQ, FastAPI, Tesseract, scikit-learn, llama.cpp + Qwen2.5, Prometheus, Grafana.

---

## O que você vai ter no final

```
Windows (host)
├─ navegador ──► painel do Proxmox, página do pipeline, RabbitMQ, Grafana
├─ WSL (Ubuntu) ──► Ansible configura tudo por SSH
└─ VirtualBox
    ├─ pve1  192.168.56.11 ─┐
    ├─ pve2  192.168.56.12  ├─ cluster Proxmox "lab" (rede host-only 192.168.56.0/24)
    └─ pve3  192.168.56.13 ─┘
```

| Contêiner (ID) | Nó | IP | O que roda |
|---|---|---|---|
| `db` (101) | pve1 | .21 | PostgreSQL: arquivos, texto, campos e histórico de cada etapa |
| `fila` (102) | pve1 | .22 | RabbitMQ: filas `ocr`, `classify` e `extract` |
| `api` (103) | pve1 | .23 | FastAPI + página de upload (porta 8000) |
| `monitor` (107) | pve1 | .27 | Prometheus (9090) e Grafana (3000) |
| `ocr` (104) | pve2 | .24 | Worker de OCR (Tesseract, português; PDFs via `pdftoppm`) |
| `classificador` (105) | pve2 | .25 | Worker de classificação (TF-IDF + regressão logística) |
| `llm` (106) | pve3 | .26 | llama.cpp com Qwen2.5-1.5B-Instruct Q4 na CPU + worker de extração |

```
upload ─► [fila ocr] ─► OCR (pve2) ─► [fila classify] ─► classificador (pve2) ─► [fila extract] ─► LLM (pve3) ─► banco (pve1)
```

- **Histórico:** cada etapa grava no banco qual contêiner e qual nó processou o documento, e quanto tempo levou.
- **Falhas:** se um contêiner cai, as mensagens esperam na fila e são processadas quando ele volta.
- **Contra alucinação:** a página marca todo valor extraído pelo LLM que não aparece no texto lido pelo OCR.

Os serviços rodam em **LXC**, e não em VMs, porque com o hypervisor do Windows ligado (WSL2 e Docker), o VirtualBox não oferece virtualização aninhada às VMs.

---

## Requisitos

| | Testado com | Mínimo provável |
|---|---|---|
| CPU | i7-13650HX (14 núcleos, 20 threads), virtualização ligada na BIOS | 8 núcleos |
| RAM | 96 GB (as VMs usam 3 × 24 GB) | 48 GB (3 × 12 GB; não testado) |
| Disco livre | ~60 GB usados (discos dinâmicos de até 64 GB por VM) | 80 GB |
| Sistema | Windows 11 Home | Windows 10/11 |
| Software | VirtualBox 7.2.22, WSL2 com Ubuntu 22.04, Docker Desktop (só para gerar as ISOs), Git | — |

---

## Passo a passo (do zero)

Rode todos os comandos no **PowerShell**, na pasta do repositório.

### 1. Clonar e instalar o que falta
```powershell
git clone https://github.com/Pimenta15/cluster-ia-lab.git
cd cluster-ia-lab
winget install Oracle.VirtualBox
wsl --install -d Ubuntu-22.04
```
Instale também o **Docker Desktop** (https://www.docker.com/products/docker-desktop/). Ele só é usado no passo 5.

### 2. Baixar a ISO do Proxmox e conferir o checksum
```powershell
Invoke-WebRequest https://enterprise.proxmox.com/iso/proxmox-ve_9.3-1.iso -OutFile "$env:USERPROFILE\Downloads\proxmox-ve_9.3-1.iso"
(Get-FileHash "$env:USERPROFILE\Downloads\proxmox-ve_9.3-1.iso" -Algorithm SHA256).Hash
```
Compare o resultado com https://enterprise.proxmox.com/iso/SHA256SUMS. Para a 9.3-1: `CC4FC97B9AC3A5712AD5B665195753571923A18E11F5C2EBB113FDC29A50BD36`.

### 3. Preparar o WSL e definir a senha do root
```powershell
wsl -d Ubuntu-22.04 -- ./ansible/preparar-wsl.sh
wsl -d Ubuntu-22.04 -- bash -c "openssl passwd -6 > segredos/root.hash"
```
- **O primeiro comando** instala o `ansible-core` 2.18 em `/opt/ansible-venv` e cria a chave SSH que vai ser instalada nos nós (`segredos/authorized_keys`).
- **O segundo** pede a senha do root duas vezes e grava **só o hash**. A senha não fica em nenhum arquivo.

A pasta `segredos/` fica fora do git.

### 4. Criar as 3 VMs
```powershell
powershell -ExecutionPolicy Bypass -File .\virtualbox\criar-vms.ps1 -IsoPath "$env:USERPROFILE\Downloads\proxmox-ve_9.3-1.iso"
```
Cria `pve1`, `pve2` e `pve3` (24 GB, 4 vCPUs e disco de até 64 GB cada; ajuste com `-MemoryMb` e `-Cpus`) na rede host-only `192.168.56.1`. Se rodar de novo, ele pula o que já existe.

### 5. Instalar o Proxmox nos nós (automático, **um de cada vez**)
Com o Docker Desktop aberto:
```powershell
powershell -ExecutionPolicy Bypass -File .\instalacao-automatica\instalar-nos.ps1 -Only pve1
powershell -ExecutionPolicy Bypass -File .\instalacao-automatica\instalar-nos.ps1 -Only pve2
powershell -ExecutionPolicy Bypass -File .\instalacao-automatica\instalar-nos.ps1 -Only pve3
```
O que o script faz:
- **Na primeira vez:** constrói a imagem Docker com o `proxmox-auto-install-assistant` (que exige Debian 13) e gera uma ISO por nó, com nome, IP, placa de rede e disco definidos (`instalacao-automatica/answer.toml.tpl`).
- **Em cada nó:** a VM instala sozinha, sem janela, e desliga; o script tira a ISO, liga pelo disco e espera o painel responder.

Cada nó leva **16 a 18 minutos**. Instale um de cada vez: com os três juntos, a CPU fica disputada e o instalador não anda. Depois de instalar, feche o Docker Desktop se precisar de memória.

Fuso e teclado estão como `America/Recife` e `pt-br` no `answer.toml.tpl`; ajuste se quiser.

### 6. Configurar tudo com o Ansible
```powershell
wsl -d Ubuntu-22.04 -- ./ansible/rodar.sh playbooks/00-base.yml
wsl -d Ubuntu-22.04 -- ./ansible/rodar.sh playbooks/01-cluster.yml
wsl -d Ubuntu-22.04 -- ./ansible/rodar.sh playbooks/02-containers.yml
wsl -d Ubuntu-22.04 -- ./ansible/rodar.sh playbooks/03-services.yml
wsl -d Ubuntu-22.04 -- ./ansible/rodar.sh playbooks/04-monitoring.yml
```

| Playbook | O que faz |
|---|---|
| `00-base.yml` | Internet pela placa NAT, repositório gratuito do Proxmox, `/etc/hosts`, confiança SSH entre os nós, watchdog que não reinicia o nó |
| `01-cluster.yml` | Cria o cluster `lab` na pve1, junta pve2 e pve3 e aumenta a tolerância do corosync |
| `02-containers.yml` | Baixa o template Debian 13 e cria os 7 contêineres LXC, cada um no seu nó |
| `03-services.yml` | PostgreSQL (UTF-8) e RabbitMQ; código, ambiente Python e serviços systemd; treino do classificador; llama.cpp (`b12870`) e modelo (1,1 GB) |
| `04-monitoring.yml` | node-exporter nos nós; Prometheus e Grafana com o painel pronto |

Os playbooks são **idempotentes**: pode rodar de novo quando quiser. As senhas internas (banco, fila, Grafana) são geradas na primeira execução e ficam em `segredos/`.

### 7. Usar
```powershell
powershell -ExecutionPolicy Bypass -File .\virtualbox\ligar-cluster.ps1
powershell -ExecutionPolicy Bypass -File .\virtualbox\desligar-cluster.ps1
```
O `ligar-cluster.ps1` liga os 3 nós sem janela e abre o painel quando ele responde. O `desligar-cluster.ps1` desliga os nós de forma limpa.

| O quê | Endereço | Login |
|---|---|---|
| Painel do Proxmox | https://192.168.56.11:8006 | `root`, realm Linux PAM, senha do passo 3 (certificado autoassinado: Avançado → Continuar) |
| Pipeline | http://192.168.56.23:8000 | — |
| Documentação da API | http://192.168.56.23:8000/docs | — |
| RabbitMQ | http://192.168.56.22:15672 | `admin`, senha em `segredos/rabbitmq_admin_password` |
| Grafana | http://192.168.56.27:3000 | sem login (somente leitura); admin com a senha em `segredos/grafana_admin_password` |
| Prometheus | http://192.168.56.27:9090/targets | — |
| llama.cpp | http://192.168.56.26:8080 | — |

---

## Testar

1. **Exemplos:** na página do pipeline, envie um dos exemplos (pessoas e empresas fictícias) e acompanhe por onde ele passa. Pela linha de comando:
   ```powershell
   curl.exe -X POST http://192.168.56.23:8000/api/examples/rg_maria_eduarda.png
   ```
2. **Falha:** no Proxmox, desligue o contêiner `ocr` (104) e envie outro documento. Ele fica em "Na fila do OCR" e o Grafana mostra o alvo fora do ar. Religue o contêiner: o documento termina sozinho.
3. **Mais comandos:** veja [`docs/comandos.md`](docs/comandos.md).

---

## Resultados medidos (num notebook, 01/12/2026)

- **Classificação:** 5 de 5 exemplos no tipo certo, com confiança de 83% a 94%. O classificador é treinado com textos sintéticos; os 100% da validação cruzada medem só esses dados.
- **Extração:** 27 de 28 campos certos. O erro restante foi marcado pela checagem contra alucinação.
- **Tempo com um documento por vez:** OCR de 2 a 13 s, classificação abaixo de 1 s, LLM de 24 a 39 s (~78% do tempo).
- **Tempo com 5 a 10 documentos ao mesmo tempo:** os 3 nós chegam perto de 100% de CPU; OCR de 5 a 53 s, LLM de 24 a 78 s.
- **Falha:** com o contêiner de OCR desligado, o documento esperou na fila e terminou 53 s depois de religar.

---

## Problemas conhecidos (e o que já está resolvido no código)

| Problema | Causa | Como ficou |
|---|---|---|
| Instalador não anda com as 3 VMs juntas | Disputa de CPU sobre o hypervisor do Windows | Instalar um nó por vez, com 4 vCPUs |
| Nós reiniciando sozinhos sob carga | O VirtualBox adianta o relógio da VM em 60 s, e o watchdog do Proxmox entende como travamento | `softdog soft_noboot=1` (não há HA) e corosync `token: 10000` |
| Nós sem internet | A 2ª placa NAT do VirtualBox usa `10.0.3.0/24` | Gateway `10.0.3.2` no `inventory.yml` |
| Texto do banco chegando como bytes | Banco criado em SQL_ASCII (contêiner sem locale) | `createdb -E UTF8 --locale=C.UTF-8` |
| Ansible do Ubuntu 22.04 falha nos nós | Versão 2.10 contra o Python 3.13 do Debian 13 | `ansible-core` 2.18 em `/opt/ansible-venv` |
| `ansible.cfg` ignorado | O Ansible ignora configuração em pasta gravável por todos (`/mnt/c`) | `ansible/rodar.sh` passa tudo por variáveis de ambiente |
| LLM até 3× mais lento | Prometheus/Grafana no mesmo nó do llama.cpp | `monitor` na pve1 |
| Uma VM trava no 1º boot | Raro, sob carga | `VBoxManage controlvm pve1 reset` |
| Template LXC não encontrado | O Proxmox troca as versões dos templates com o tempo | Ver o nome atual com `pveam available --section system \| grep debian-13` e ajustar `lxc_template` em `ansible/group_vars/all.yml` |

---

## Ajustes comuns

- **Menos RAM:** `criar-vms.ps1 -MemoryMb 12288`. Os contêineres somam cerca de 7 GB no pve1, 5 GB no pve2 e 6 GB no pve3.
- **Outra rede:** troque `192.168.56.x` em `ansible/inventory.yml`, `ansible/group_vars/all.yml` e `instalacao-automatica/gerar-isos.sh`, e o IP host-only em `criar-vms.ps1`.
- **Outro modelo de LLM:** `model_url` e `model_file` no play "LLM server" de `ansible/playbooks/03-services.yml`.
- **GPU, escala e MLOps:** veja [`docs/escala-gpu-mlops.md`](docs/escala-gpu-mlops.md).

---

## Estrutura do repositório

```
virtualbox/              criar, ligar e desligar as VMs (PowerShell)
instalacao-automatica/   ISO de instalação automática por nó (answer file + Docker)
ansible/                 inventário, variáveis, playbooks 00–04, templates e o painel do Grafana
pipeline/                código do pipeline (API, workers, treino, exemplos, página)
docs/                    comandos, escala, GPU e MLOps
segredos/                (criada na sua máquina; fora do git) hash do root, chaves e senhas geradas
```

## Licença

MIT. Veja [`LICENSE`](LICENSE).
