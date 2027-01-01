# AssetTrack

![Demonstração do AssetTrack](assets/demo.svg)

**Saiba o que você tem, quanto vale hoje e quanto custaria repor.** O AssetTrack
é um inventário local em linha de comando para casas e pequenas empresas: cada
bem com data e preço de compra, número de série, fim da garantia, valor atual
depreciado e valor de reposição — exatamente o registro que um sinistro de
seguro ou uma ligação para a garantia pede. Um único arquivo JSON na sua
máquina. Sem conta, sem nuvem, sem telemetria, zero dependências.

Versão **1.0.0** · Python 3.11+ · Licença MIT · Autor: Marcelo Sampaio Rego

## Por que

Quando um notebook quebra, a seguradora pergunta: *quando comprou, quanto
pagou, qual o número de série, ainda está na garantia, quanto custa um novo?*
O AssetTrack mantém um inventário honesto e pesquisável e calcula os números:
status de garantia por bem, depreciação linear por categoria e o valor total de
reposição de tudo o que você possui — o valor que a apólice deveria cobrir.

## Funcionalidades

- **Registro completo do bem** — nome, categoria, cômodo, marca, modelo, série,
  data e preço de compra (dinheiro exato com `Decimal`), moeda, meses de
  garantia, valor de reposição, observações e etiquetas.
- **Garantia** — `garantia até = compra + meses de garantia` (meses de
  calendário, seguro no fim do mês), com status ativa/expirada em cada listagem.
- **Depreciação determinística** — linear por categoria (eletrônicos 20%/ano,
  eletrodomésticos 15%/ano, ferramentas 12%/ano, móveis e outros 10%/ano),
  idade em meses inteiros de calendário, perda limitada a 90%. Fixe o "hoje"
  com `ASSETTRACK_TODAY` para relatórios reproduzíveis.
- **Estatísticas** — totais de compra, valor atual e reposição, recortes por
  categoria e cômodo, garantias ativas/expiradas e bens mais valiosos.
- **Série protegida** — números de série únicos (sem diferenciar maiúsculas) em
  todo o inventário, validados ao adicionar, atualizar, importar e carregar.
- **Armazenamento seguro** — escrita atômica (temporário + rename + fsync),
  backup `.bak` a cada gravação e guarda contra corrupção que se recusa a
  carregar um arquivo quebrado **sem sobrescrevê-lo**.
- **Exportações seguras** — JSON, CSV (injeção de fórmula neutralizada),
  Markdown (pipes escapados) e HTML (totalmente escapado).
- **Importação tudo-ou-nada** — uma linha inválida, id ou série duplicados
  abortam a importação inteira.
- **Validação rigorosa** — datas reais de calendário, sem compra no futuro,
  sem valores negativos/NaN/infinitos ou em notação científica, garantia de
  0 a 600 meses, moeda com 3 letras.

## Instalação

```bash
pip install .
# ou, para desenvolvimento:
pip install -e .
```

Somente a biblioteca padrão do Python (3.11+).

## Uso rápido

```bash
assettrack add "Notebook Dell XPS 13" --category electronics \
  --purchase-date 2024-06-15 --price 7500.00 --room Office \
  --brand Dell --model "XPS 13 9310" --serial NB-2024-001 --warranty-months 24
assettrack list
assettrack stats
assettrack demo   # demonstração isolada em loja temporária; não toca nos seus dados
```

Saída real completa em `docs/demo-output.txt` (com `ASSETTRACK_TODAY=2026-12-31`):
5 bens, compra total 19350.00, valor atual 11108.00, reposição 20250.00,
garantias: 1 ativa, 4 expiradas.

## Comandos

| Comando | O que faz |
|---|---|
| `add NOME --category C --purchase-date DATA --price X [...]` | Adiciona um bem (id automático) |
| `list [--category C] [--room R] [--tag T] [--search TEXTO]` | Lista com filtros opcionais |
| `show ID` | Detalhe JSON com garantia, valor atual e reposição calculados |
| `update ID [--name ...] [--price ...] ...` | Atualiza campos (validado antes de salvar) |
| `remove ID` | Remove um bem |
| `search TEXTO` | Busca em nome, categoria, cômodo, marca, modelo, série, notas e tags |
| `stats` | Totais, recortes por categoria/cômodo, garantias e top bens |
| `export [--format json\|csv\|md\|html] [--out ARQUIVO]` | Exporta o inventário |
| `import ARQUIVO` | Importa uma lista JSON de bens, tudo-ou-nada |
| `demo` | Demonstração em loja temporária (nunca toca no seu arquivo) |
| `version` / `--version` | Mostra a versão |

Códigos de saída: **0** sucesso, **1** erro de domínio/armazenamento,
**2** erro de uso (argparse).

## Configuração

| Variável | Significado |
|---|---|
| `ASSETTRACK_FILE` | Caminho do arquivo de dados (padrão `~/.assettrack/assets.json`) |
| `ASSETTRACK_TODAY` | Fixa o "hoje" como `YYYY-MM-DD` (demos, relatórios, testes) |

Guia de uso detalhado em [docs/USAGE.md](docs/USAGE.md).

## Testes

```bash
python3 -m unittest discover -s tests
# Ran 95 tests — OK
```

A matriz completa está em [TESTES.md](TESTES.md). Limitações conhecidas: loja
de usuário único (sem trava para múltiplos processos), totais somam os valores
na moeda registrada de cada bem (use uma moeda por arquivo para totais
significativos) e a depreciação é uma estimativa linear contábil, não uma
avaliação de mercado.

## Licença

MIT — veja [LICENSE](LICENSE). Copyright (c) 2026 Marcelo Sampaio Rego.

---

**In English:** see [README.md](README.md).
