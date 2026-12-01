# Escala, GPU, MLOps e perguntas frequentes

Perguntas frequentes sobre o laboratório, como ele pode escalar, como usar GPU e o que já está pronto de MLOps.
- **Medido:** foi testado no cluster em 01/12/2026.
- **Não testado:** é caminho conhecido, mas não foi feito neste laboratório.

---

## 1. Para que serve o sistema

Ele automatiza a **triagem de documentos**:
1. Recebe um PDF ou uma foto.
2. Lê o texto (OCR).
3. Descobre o tipo do documento: identidade, comprovante de residência, histórico escolar, nota fiscal ou contrato.
4. Extrai os campos importantes (nome, CPF, datas, valores) para uma pessoa conferir.

Onde isso entra: matrícula e bolsas em universidades, RH, clínicas, cartórios e cadastro de clientes. O ganho é tirar o trabalho repetitivo de digitação e deixar a pessoa só conferindo.

A arquitetura imita um pipeline de documentos em produção, com código próprio e dados fictícios.

---

## 2. Função de cada peça

| Peça | Onde | Função | Por que existe |
|---|---|---|---|
| **Proxmox VE 9.3** | 3 VMs (pve1–pve3) | Hypervisor: cria e gerencia VMs e contêineres, com painel web | É o mesmo do cluster de produção; tem cluster, migração, backup e HA |
| **Cluster “lab” (corosync)** | os 3 nós | Os nós se enxergam como um só e votam (quórum) | Painel único, migração entre nós e base para HA |
| **LXC** | 7 contêineres | Isolamento leve, com o kernel compartilhado com o nó | O VirtualBox aqui não permite VM dentro de VM |
| **Ansible** | WSL | Configura tudo por SSH, a partir de arquivos | Infra como código: reproduzível e idempotente |
| **API (FastAPI)** | `api`, pve1 | Recebe o upload, grava no banco, publica na fila e serve a página | Porta de entrada única |
| **RabbitMQ** | `fila`, pve1 | Filas `ocr`, `classify` e `extract`, persistentes | Desacopla as etapas e guarda o trabalho se um worker cai |
| **PostgreSQL** | `db`, pve1 | Arquivo, texto, tipo, campos e histórico de cada etapa | Fonte única da verdade; dispensa disco compartilhado |
| **Worker OCR (Tesseract)** | `ocr`, pve2 | PDF/imagem → texto | Primeiro passo de qualquer documento escaneado |
| **Worker classificador** | `classificador`, pve2 | Texto → tipo do documento (TF-IDF + regressão logística) | Barato e rápido (<1 s); decide quais campos pedir ao LLM |
| **llama.cpp + Qwen2.5-1.5B** | `llm`, pve3 | Texto + tipo → campos em JSON | Extração flexível sem regras manuais, rodando local |
| **Worker extrator** | `llm`, pve3 | Monta o pedido, chama o LLM e grava os campos | Tenta de novo se o LLM ainda está carregando |
| **Prometheus** | `monitor`, pve1 | Coleta métricas de 16 alvos a cada 10 s | Observabilidade |
| **Grafana** | `monitor`, pve1 | Painel com filas, tempos, CPU, memória e tokens/s | Mostra o sistema por dentro; achou o problema do monitor |
| **node-exporter** | nós e contêineres | CPU, memória e disco | Saúde da infraestrutura |

---

## 3. Perguntas prováveis

### Arquitetura e infraestrutura

**Por que Proxmox e não Kubernetes?**
O objetivo era reproduzir um cluster de produção real, que é Proxmox com serviços em VMs e contêineres. Kubernetes seria um próximo passo natural para escalar os workers automaticamente (por exemplo, o KEDA escala pelo tamanho da fila), mas teria outra camada para explicar e manter.

**Por que contêineres LXC e não VMs dentro do Proxmox?**
Com o WSL2 e o Docker, o Windows liga o próprio hypervisor, e aí o VirtualBox não oferece virtualização aninhada. Sem isso, o Proxmox não roda VMs, mas roda LXC, que não precisa dela. Num servidor de verdade seriam VMs ou LXC, conforme o caso.

**Qual a diferença entre LXC e Docker?**
Os dois usam o kernel do host. O LXC é um "sistema inteiro" (tem systemd, SSH, pacotes) e se comporta como uma VM leve. O Docker empacota um processo por imagem. O Proxmox gerencia LXC nativamente.

**Por que filas e não uma etapa chamando a outra por HTTP?**
Por três motivos:
- **Desacoplamento:** cada etapa anda no seu ritmo.
- **Resiliência:** se uma etapa cai, o trabalho espera na fila. Foi testado: 53 s depois de religar, o documento estava concluído.
- **Escala:** dá para colocar vários workers na mesma fila.

**Por que o arquivo fica no PostgreSQL?**
Assim nenhum nó precisa de disco compartilhado, e a fila carrega só o número do documento. Para volume grande, o certo é guardar o arquivo num armazenamento de objetos (MinIO ou S3) e só o endereço no banco.

**O que acontece se o nó da fila ou do banco cair?**
Hoje, banco e fila são ponto único de falha. As mensagens já na fila estão gravadas em disco e voltam junto com o contêiner, mas enquanto ele está fora a API não consegue aceitar documentos novos. Para resolver:
- RabbitMQ em cluster de 3 nós, com quorum queues;
- PostgreSQL com réplica;
- HA do Proxmox com disco compartilhado (Ceph).

**E se um nó inteiro cair?**
Os contêineres daquele nó param. O que está na fila espera, desde que o nó da fila esteja de pé. Com HA configurado, o Proxmox religaria os contêineres em outro nó; isso exige disco compartilhado e é um dos próximos passos.

**Quanto custa?**
Zero em licença: Proxmox, Ansible, PostgreSQL, RabbitMQ, Tesseract, llama.cpp, Qwen, Prometheus e Grafana são abertos. O custo é o hardware.

### Infraestrutura como código

**O que é idempotente?**
Rodar o playbook de novo leva ao mesmo estado, sem duplicar nada: ele só muda o que está diferente. Foi assim que corrigi cada problema; mudava o playbook e rodava de novo.

**O que precisou ser feito à mão?**
- instalar o VirtualBox e baixar a ISO;
- definir a senha do root, da qual só o hash fica guardado;
- uma migração de contêiner (`pct migrate`).

Todo o resto é script ou playbook.

**Como as senhas são tratadas?**
- **Root dos nós:** nunca aparece em arquivo; só o hash vai para a ISO.
- **Senhas internas** (banco, fila, Grafana): o Ansible gera na primeira execução e guarda em `segredos\`, fora do código.
- **Acesso aos nós:** o Ansible entra por chave SSH.

O próximo passo seria um cofre de segredos (Vault) e TLS entre os serviços.

### IA e modelos

**Por que um classificador clássico e não o próprio LLM para classificar?**
Custo e velocidade: o classificador leva menos de 1 s, e o LLM, cerca de 30 s. Ele também decide quais campos pedir ao LLM, o que deixa a extração mais certeira.

**Os 100% do classificador não são suspeitos?**
São, e por isso digo que valem só para os dados sintéticos: os textos de treino de cada tipo são muito diferentes entre si. O teste que vale foi com os 5 documentos renderizados e lidos pelo OCR, em que o tipo saiu certo nos 5, com confiança de 83% a 94%. Para medir de verdade, seria preciso um conjunto real e rotulado.

**O LLM inventa dados?**
Pode inventar. Por isso:
- a resposta é forçada num JSON com os campos certos;
- a tela marca todo valor que não aparece no texto do OCR. No exemplo do RG, pegou o "EDUARDE".

**Por que não usar o GPT ou outra API na nuvem?**
- **Privacidade:** documentos pessoais não saem da máquina, o que importa para a LGPD.
- **Custo e funcionamento offline.**
- **O preço disso:** o modelo local é menor e erra mais.

**Por que o Qwen2.5 de 1,5B?**
Ele cabe na CPU com quantização Q4 (1,1 GB), segue bem o formato JSON e responde em cerca de 30 s aqui. Um modelo maior erraria menos, mas seria mais lento sem GPU.

**Como você mede a qualidade?**
Aqui: tipo certo (5/5) e campos certos (27/28) num conjunto pequeno e fictício. Em produção:
- acerto por campo num conjunto rotulado;
- a taxa de campos marcados pela checagem;
- a taxa de correção feita pelas pessoas que conferem.

### Resultados e desempenho

**Quantos documentos por hora?**
É uma estimativa, limitada pelo LLM:
- **sozinho:** ~30 s por documento, o que dá ~120 por hora no máximo;
- **com vários documentos ao mesmo tempo:** os três nós chegam perto de 100% de CPU, o LLM vai de 24 a 78 s e o OCR de 5 a 53 s (medido), então algo como 50 a 60 por hora.

Com GPU, o LLM seria várias vezes mais rápido.

**Onde está o gargalo?**
No LLM (~78% do tempo de um documento) e, sob carga, na CPU do notebook, que as 3 VMs dividem.

**Por que a migração levou 26 minutos?**
O Proxmox copiou o disco inteiro de 6 GB por SSH, pela rede virtual do VirtualBox, que é lenta. Num cluster real, com rede de verdade ou disco compartilhado, seria muito mais rápido; com Ceph, seria quase instantâneo.

### MLOps

**Onde está o MLOps nisso?**
Na forma de levar modelos para produção e mantê-los lá. A tabela da seção 6 mostra o que está pronto e o que falta.

---

## 4. Como o sistema pode escalar

| O que escalar | Como fazer | Situação |
|---|---|---|
| **Mais documentos no OCR** | Mais workers na mesma fila (*competing consumers*). Com `prefetch=1`, o RabbitMQ distribui um documento por worker. Basta criar outro contêiner com o mesmo serviço, por exemplo clonando o 104. | O código já permite; não testado com 2 workers |
| **Mais processos por contêiner** | Unidades systemd do tipo `lab-worker-ocr@1`, `@2`… | Não feito |
| **LLM mais rápido** | GPU (seção 5); `--parallel` no llama-server; vLLM, que atende vários pedidos juntos | Não feito |
| **Mais nós** | Instalar outro Proxmox com a ISO automática, colocá-lo no inventário, rodar o `00-base.yml` e o `01-cluster.yml`, que junta o nó sem senha | Os playbooks já fazem isso; não testado com um 4º nó |
| **Banco** | Réplica de leitura, PgBouncer, arquivos num armazenamento de objetos | Não feito |
| **Fila** | Cluster RabbitMQ de 3 nós com quorum queues | Não feito |
| **Alta disponibilidade** | Disco compartilhado (Ceph) + `ha-manager add ct:104` | Não feito |
| **Escala automática** | Kubernetes (k3s) com KEDA escalando os workers pelo tamanho da fila | Ideia |

**Um detalhe honesto:** hoje os playbooks tratam cada serviço pelo nome (`ocr`, `llm`). Para escalar de verdade, o passo é transformá-los em grupos (`workers_ocr: [ocr, ocr2]`), e o mesmo playbook passa a instalar N workers.

---

## 5. Como criar uma VM com placa de vídeo

### Cenário A: servidor Proxmox com GPU dedicada (não testado neste laboratório)
É o jeito comum em clusters Proxmox de produção: uma GPU passada para uma VM. Uma GPU passada inteira só serve **uma VM por vez**.

1. **BIOS:** ligar VT-d (Intel) ou AMD-Vi, e "Above 4G decoding".
2. **IOMMU no Proxmox:** em kernels recentes já vem ligado. Conferir com o comando abaixo. Se não aparecer, adicionar `intel_iommu=on iommu=pt` em `GRUB_CMDLINE_LINUX_DEFAULT` (`/etc/default/grub`) e rodar `update-grub` (ou `proxmox-boot-tool refresh`).
   ```bash
   dmesg | grep -e DMAR -e IOMMU
   ```
3. **Módulos do vfio:**
   ```bash
   printf "vfio\nvfio_iommu_type1\nvfio_pci\n" >> /etc/modules
   ```
4. **Achar a GPU e os IDs:**
   ```bash
   lspci -nn | grep -i nvidia     # ex.: 01:00.0 ... [10de:xxxx] e 01:00.1 áudio [10de:yyyy]
   ```
5. **Reservar a GPU para o vfio** (o host não a usa):
   ```bash
   echo "options vfio-pci ids=10de:xxxx,10de:yyyy" > /etc/modprobe.d/vfio.conf
   printf "blacklist nouveau\nblacklist nvidia\n" > /etc/modprobe.d/blacklist-gpu.conf
   update-initramfs -u -k all && reboot
   lspci -nnk -s 01:00.0          # deve mostrar "Kernel driver in use: vfio-pci"
   ```
6. **Criar a VM** (máquina q35 com UEFI; secure boot desligado para o driver NVIDIA carregar):
   ```bash
   qm create 120 --name vm-gpu --memory 16384 --cores 8 --machine q35 --bios ovmf \
     --efidisk0 local-lvm:1,efitype=4m,pre-enrolled-keys=0 --scsi0 local-lvm:64 \
     --net0 virtio,bridge=vmbr0 --ostype l26 --cdrom local:iso/debian-13.iso
   qm set 120 --hostpci0 0000:01:00,pcie=1
   ```
   Pelo painel: VM → **Hardware → Add → PCI Device** → escolher a GPU, marcar **All Functions** e **PCI-Express**. Em cluster, cadastrar antes em **Datacenter → Resource Mappings → PCI** para a VM poder ir para outro nó com GPU igual.
7. **Dentro da VM:**
   - instalar o driver NVIDIA e conferir com `nvidia-smi`;
   - depois, o llama.cpp com CUDA (`-ngl 99` põe as camadas na GPU), ou Docker com `nvidia-container-toolkit` e `--gpus all`.

**Se a VM já existe:**
- dá para só adicionar o `hostpci0`. Se ela usa SeaBIOS (padrão antigo), para uso só de cálculo (CUDA) costuma funcionar sem `pcie=1`;
- trocar uma VM já instalada de SeaBIOS para UEFI quebra o boot. Se der problema, é mais fácil criar uma VM nova já com OVMF.

**Para dividir uma GPU entre vários contêineres:** em vez de passar para uma VM, instala-se o driver NVIDIA no próprio nó Proxmox e dão-se os dispositivos aos LXC (Proxmox 8.1+). Dentro de cada contêiner vai o mesmo driver, sem o módulo de kernel (`--no-kernel-module`). Vários contêineres usam a mesma GPU, mas sem isolamento de memória.
```bash
pct set 106 --dev0 /dev/nvidia0 --dev1 /dev/nvidiactl --dev2 /dev/nvidia-uvm --dev3 /dev/nvidia-uvm-tools
```

### Cenário B: não tem GPU
- **CPU, como aqui:** modelo pequeno quantizado (Q4) e threads iguais aos núcleos do nó.
- **Nó de GPU de fora do cluster:** qualquer máquina com GPU rodando `llama-server` ou vLLM na rede. O worker só precisa do endereço (`LLM_URL`).
- **Nuvem com GPU:** paga por hora, ligada ao cluster por VPN. Desvantagem: os documentos saem da máquina.

### Cenário C: este notebook (RTX 4050 de 6 GB) (não testado)
O VirtualBox não passa a GPU para as VMs no Windows. O caminho é rodar o LLM com CUDA no próprio Windows e apontar o cluster para ele:
1. Baixar o llama.cpp para Windows com CUDA (release `win-cuda` do GitHub `ggml-org/llama.cpp`).
2. Copiar o modelo do contêiner:
   ```powershell
   wsl -d Ubuntu-22.04 -- scp root@192.168.56.26:/opt/llama.cpp/models/qwen2.5-1.5b-instruct-q4_k_m.gguf /mnt/c/Users/SEU_USUARIO/Downloads/
   ```
3. Rodar no Windows, escutando só na rede do cluster:
   ```powershell
   .\llama-server.exe -m $env:USERPROFILE\Downloads\qwen2.5-1.5b-instruct-q4_k_m.gguf -ngl 99 --host 192.168.56.1 --port 8080 --metrics
   ```
   Liberar a porta 8080 no firewall do Windows quando ele pedir.
4. No contêiner `llm`, trocar `LLM_URL=http://127.0.0.1:8080` por `LLM_URL=http://192.168.56.1:8080` em `/etc/lab-pipeline.env` e rodar `systemctl restart lab-worker-extractor`.

---

## 6. MLOps: o que está pronto e o que falta

| Prática de MLOps | Situação aqui | Próximo passo |
|---|---|---|
| Infra como código | **Pronto:** ISO automática + 5 playbooks Ansible | Testar a recriação do zero num CI |
| Deploy reproduzível | **Pronto:** playbooks idempotentes; versão do llama.cpp e modelo fixados nas variáveis | Imagens versionadas por release |
| Monitoramento do sistema | **Pronto:** Prometheus + Grafana com 16 alvos | Alertas (fila parada, alvo fora do ar) |
| Monitoramento do modelo | **Parcial:** confiança do classificador e checagem contra alucinação | Acompanhar a distribuição de tipos e de confiança (drift) e a taxa de campos marcados |
| Versionamento de modelo | **Parcial:** arquivo e build fixados no Ansible | Registro de modelos (MLflow) |
| Retreino | **Manual:** o playbook treina o classificador | Retreinar com documentos revisados por pessoas |
| CI/CD | **Não há** | GitHub Actions com testes, `ansible-lint` e deploy na homologação |
| Testes | **Só ponta a ponta manual** (5 exemplos e falha ao vivo) | Testes unitários dos workers e de integração com a fila |
| Segurança | **Parcial:** segredos fora do código, root por chave, rede isolada | Vault, TLS, chave de API no llama-server |
| Dados e LGPD | **Fictícios** | Anonimização e controle de acesso para documentos reais |

---

## 7. Oportunidades

- **Produto:** triagem de documentos para matrícula, bolsas, RH e cadastro, com uma pessoa só conferindo.
- **Laboratório de ensino:** um cluster inteiro de MLOps num notebook, recriável com um comando. Serve para aulas de infraestrutura, filas e observabilidade.
- **Homologação barata:** testar mudanças de infraestrutura (versão do Proxmox, Ansible, serviços) antes de levar para o cluster real.
- **Com GPU:** um modelo maior (7B) e respostas várias vezes mais rápidas.
- **Com dados reais revisados:** fechar o ciclo de MLOps (revisão humana → novo treino → nova versão → monitorar) e medir a acurácia de verdade.
- **Escala:** o mesmo desenho vira Kubernetes, com escala automática pela fila, sem mudar o código dos workers.

---
