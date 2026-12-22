# VLI – Mural Digital TV (Flask + SQLite)

Mural digital para TV com playlist de slides (site, imagem, vídeo, documento e slide institucional) e painel Admin protegido por senha. Mesmo visual do HTML original; o Firebase foi substituído por uma API Flask com banco SQLite.

## Como rodar
```bash
python -m venv venv
venv\Scripts\activate          # Windows  (Linux/Mac: source venv/bin/activate)
pip install -r requirements.txt
python app.py
```
Abra http://localhost:5000. Na TV, use http://IP-DA-MAQUINA:5000 (mesma rede).
O banco `mural.db` é criado sozinho na primeira execução, já com 3 itens de exemplo.

## Configuração (variáveis de ambiente, opcionais)
| Variável | Padrão | Uso |
|---|---|---|
| `VLI_ADMIN_PASSWORD` | `@123` | Senha do painel Admin |
| `VLI_SECRET_KEY` | (fixa) | Chave da sessão — troque em produção |
| `VLI_DB_PATH` | `mural.db` | Caminho do banco SQLite |
| `PORT` | `5000` | Porta do servidor |

## Estrutura
```
app.py               # Flask + SQLite + API REST
templates/index.html # Tela da TV + painel Admin
requirements.txt
```

## API
| Método | Rota | Admin? |
|---|---|---|
| GET | `/api/playlist` | não |
| GET | `/api/version` | não |
| POST | `/api/login` / `/api/logout` | — |
| POST | `/api/playlist` | sim |
| PUT | `/api/playlist/<id>` | sim |
| POST | `/api/playlist/<id>/toggle` | sim |
| POST | `/api/playlist/<id>/move` (`{"direction":"up"\|"down"}`) | sim |
| DELETE | `/api/playlist/<id>` | sim |

A TV consulta `/api/version` a cada 10 s e só recarrega quando algo mudou no banco.
