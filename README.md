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
| `VLI_UPLOAD_DIR` | `uploads/` | Pasta onde ficam os arquivos enviados |
| `VLI_MAX_UPLOAD_MB` | `500` | Tamanho máximo de cada arquivo enviado |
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
| POST | `/api/upload` (multipart, campo `file`) | sim |
| GET | `/uploads/<arquivo>` | não |

## Upload de arquivos
No painel Admin, além de colar uma URL, dá para enviar um arquivo do computador (clique ou arraste).
Formatos aceitos: imagens (png, jpg, jpeg, gif, webp, bmp), vídeos (mp4, webm, ogg/ogv, mov, m4v) e PDF.
O tipo de mídia é preenchido automaticamente. Os arquivos ficam em `uploads/` e são apagados
quando o item que os usa é excluído ou trocado por outra URL.

A TV consulta `/api/version` a cada 10 s e só recarrega quando algo mudou no banco.
