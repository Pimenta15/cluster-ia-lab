# Cola de comandos e solução de problemas

Todos os comandos são para rodar no **PowerShell do Windows**, na pasta do repositório. Os que falam com o cluster passam pelo Ubuntu do WSL, onde está a chave SSH do Ansible (`root@` nos nós e nos contêineres, sem senha).

---

## Endereços

| O quê | Endereço | Login |
|---|---|---|
| Proxmox (pve1, pve2, pve3) | https://192.168.56.11:8006 · .12 · .13 | `root`, Linux PAM, sua senha |
| Pipeline (página) | http://192.168.56.23:8000 | — |
| API (documentação) | http://192.168.56.23:8000/docs | — |
| RabbitMQ | http://192.168.56.22:15672 | `admin`; senha em `segredos\rabbitmq_admin_password` |
| Grafana | http://192.168.56.27:3000 | sem login; admin com a senha em `segredos\grafana_admin_password` |
| Prometheus | http://192.168.56.27:9090/targets | — |
| llama.cpp (interface do LLM) | http://192.168.56.26:8080 | — |

| Contêiner | ID | Nó | IP | Serviços (systemd) |
|---|---|---|---|---|
| db | 101 | pve1 | .21 | `postgresql` |
| fila | 102 | pve1 | .22 | `rabbitmq-server` |
| api | 103 | pve1 | .23 | `lab-api` |
| ocr | 104 | pve2 | .24 | `lab-worker-ocr` |
| classificador | 105 | pve2 | .25 | `lab-worker-classifier` |
| llm | 106 | pve3 | .26 | `llama-server`, `lab-worker-extractor` |
| monitor | 107 | pve1 | .27 | `prometheus`, `grafana-server` |

---

## Ligar, abrir a demo e desligar

Liga as 3 VMs sem janela e abre as 4 abas da demonstração:
```powershell
powershell -ExecutionPolicy Bypass -File .\virtualbox\abrir-demo.ps1
```

Só ligar e abrir o painel do Proxmox:
```powershell
powershell -ExecutionPolicy Bypass -File .\virtualbox\ligar-cluster.ps1
```

Desligar o cluster de forma limpa (botão de energia virtual):
```powershell
powershell -ExecutionPolicy Bypass -File .\virtualbox\desligar-cluster.ps1
```

Ver quais VMs estão ligadas:
```powershell
& 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe' list runningvms
```

---

## Ver o estado

Cluster, quórum e nós:
```powershell
wsl -d Ubuntu-22.04 -e ssh root@192.168.56.11 "pvecm status | grep -E 'Nodes|Quorate'; pvesh get /nodes --output-format text --noborder"
```

Contêineres de cada nó:
```powershell
wsl -d Ubuntu-22.04 -e bash -c 'for n in 11 12 13; do ssh root@192.168.56.$n ''hostname; pct list''; done'
```

Situação dos documentos e tamanho das filas:
```powershell
curl.exe http://192.168.56.23:8000/api/overview
```

Saúde da API (testa banco e fila):
```powershell
curl.exe http://192.168.56.23:8000/api/health
```

Alvos fora do ar no Prometheus (resposta `0` = tudo no ar):
```powershell
curl.exe -s "http://192.168.56.27:9090/api/v1/query?query=count(up==0)%20or%20vector(0)"
```

---

## Pipeline pela linha de comando

Enviar um exemplo (exemplos: `rg_maria_eduarda.png`, `conta_luz_rafael.png`, `historico_julia.pdf`, `nfse_lab_digital.png`, `contrato_aluguel.pdf`):
```powershell
curl.exe -X POST http://192.168.56.23:8000/api/examples/rg_maria_eduarda.png
```

Enviar um arquivo seu:
```powershell
curl.exe -F "file=@$env:USERPROFILE\Downloads\documento.pdf" http://192.168.56.23:8000/api/documents
```

Ver um documento (troque o 5 pelo número):
```powershell
curl.exe http://192.168.56.23:8000/api/documents/5
```

Reprocessar um documento que falhou ou terminou (recomeça da etapa onde parou):
```powershell
curl.exe -X POST http://192.168.56.23:8000/api/documents/5/retry
```

Abrir a página direto num documento: http://192.168.56.23:8000/?doc=5

---

## Falha ao vivo por comando (alternativa ao painel)

Desligar o contêiner de OCR:
```powershell
wsl -d Ubuntu-22.04 -e ssh root@192.168.56.12 "pct shutdown 104 && pct status 104"
```

Religar:
```powershell
wsl -d Ubuntu-22.04 -e ssh root@192.168.56.12 "pct start 104 && pct status 104"
```

---

## Logs e reinício de serviços

Logs ao vivo do worker de OCR (troque IP e serviço conforme a tabela; Ctrl+C sai):
```powershell
wsl -d Ubuntu-22.04 -e ssh root@192.168.56.24 "journalctl -u lab-worker-ocr -f"
```

Últimas linhas do extrator e do LLM:
```powershell
wsl -d Ubuntu-22.04 -e ssh root@192.168.56.26 "journalctl -u lab-worker-extractor -n 30 --no-pager; journalctl -u llama-server -n 10 --no-pager"
```

Reiniciar um serviço:
```powershell
wsl -d Ubuntu-22.04 -e ssh root@192.168.56.26 "systemctl restart llama-server lab-worker-extractor"
```

Ver se todos os serviços do pipeline estão ativos:
```powershell
wsl -d Ubuntu-22.04 -e bash -c 'for h in 23:lab-api 24:lab-worker-ocr 25:lab-worker-classifier 26:llama-server 26:lab-worker-extractor 27:grafana-server; do echo $h $(ssh root@192.168.56.${h%%:*} systemctl is-active ${h#*:}); done'
```

---

## Ansible (refazer ou corrigir a configuração)

Os playbooks podem ser rodados de novo a qualquer momento: só mudam o que estiver diferente.
```powershell
wsl -d Ubuntu-22.04 -- ./ansible/rodar.sh playbooks/03-services.yml
```

| Playbook | Quando rodar |
|---|---|
| `00-base.yml` | Rede, repositórios ou confiança SSH entre os nós |
| `01-cluster.yml` | Formar o cluster ou juntar um nó novo |
| `02-containers.yml` | Recriar um contêiner que sumiu |
| `03-services.yml` | Código, banco, fila ou modelos (use `--limit api` para um só) |
| `04-monitoring.yml` | Prometheus, Grafana e painel |

---

## Solução de problemas

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| Painel do Proxmox não abre | VMs ainda subindo (levam 1 a 3 min) | Esperar; `VBoxManage list runningvms` para conferir |
| Uma VM não responde nem a ping, e a tela parou após "logical volume(s) ... now active" | Travou no boot (já aconteceu uma vez com a pve1) | `& 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe' controlvm pve1 reset` (troque pve1); volta em ~1 min |
| Documento parado em "Na fila do OCR" sem ninguém ter desligado nada | Worker do OCR caiu | Ver logs; `systemctl restart lab-worker-ocr` no .24 |
| Documento em "Falhou" com erro 503 | LLM ainda carregando o modelo (~30 s após religar) | Esperar e clicar em **Reprocessar** |
| Extração muito lenta (mais de 1 min) | CPU disputada: jogos, Docker ou muitos documentos ao mesmo tempo | Fechar programas; mandar um documento por vez |
| Grafana sem dados ou na tela de carregamento | Grafana leva alguns segundos para abrir | Recarregar a página; conferir os alvos em http://192.168.56.27:9090/targets |
| "Alvos fora do ar" maior que 0 sem falha proposital | Algum contêiner ou serviço caiu | Ver no Grafana qual alvo está vermelho; religar o contêiner ou o serviço |
| Aviso de certificado no Proxmox | Certificado autoassinado (normal) | **Avançado → Continuar** |
| Erro de SSH "Host key verification failed" | Contêiner recriado com chave nova | `wsl -d Ubuntu-22.04 -- ssh-keygen -R 192.168.56.24` (troque o IP) |
| Um nó reiniciou sozinho | Antes era o watchdog (já corrigido com `soft_noboot=1`) | Contêineres e serviços voltam sozinhos; esperar 1 a 2 min |

---

## Operações demoradas (evite durante uma demonstração)

- **Migrar um contêiner** (`pct migrate`): levou 26 minutos aqui.
- **Rodar playbooks inteiros:** levam vários minutos.
- **Enviar muitos documentos de uma vez:** o LLM processa um por vez, cerca de 30 s cada.
