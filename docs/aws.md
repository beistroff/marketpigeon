# AWS setup

Watches and predictions are stored in DynamoDB. Two settings turn on the rest: `SENTINEL_KEYS` is the SSM Parameter Store path that holds your API keys (any path you like, `/my/keys/` below), and `SENTINEL_JOURNAL=dynamodb` keeps the trade journal in DynamoDB instead of a local file. You need an AWS account, the [AWS CLI](https://aws.amazon.com/cli/) and credentials in one of the usual places (a profile, environment variables or an instance role). At this size both normally cost next to nothing; check the current AWS prices.

The region is `us-east-1` unless `AWS_REGION` says otherwise. Create everything in the same one.

## Credentials

On your own computer, keep the AWS credentials in [aws-vault](https://github.com/ByteNess/aws-vault) instead of a plain-text file: it stores them in the macOS Keychain or Windows Credential Manager and hands them to one command at a time.

```bash
aws-vault add pigeon    # asks for the access key and the secret
export SENTINEL_KEYS=/my/keys/    # PowerShell: $env:SENTINEL_KEYS='/my/keys/'
aws-vault exec pigeon -- pigeon snapshot BTC --format telegram
```

In Git Bash on Windows, run `export MSYS_NO_PATHCONV=1` first, here and below, or `/my/keys/` is changed into a Windows path.

Give the AWS user only the [permissions](#permissions) below.

## Keys

| Parameter | Where from | Used by |
| --- | --- | --- |
| `/my/keys/cmc_api_key` | [CoinMarketCap](https://coinmarketcap.com/api/), free Basic plan | `market overview`, `scan`, `brief`, the market block of `snapshot`, `paper buy` |
| `/my/keys/newsapi_key` | [NewsAPI](https://newsapi.org/), free Developer plan. Leave it out if you don't want it | `news long`, `news world`, `coin_news` in `snapshot` |

Store a key as a `SecureString` without leaving it in the shell history:

```bash
read -rs KEY   # paste the key, press Enter
aws ssm put-parameter --region us-east-1 --name /my/keys/cmc_api_key --type SecureString --value "$KEY" --overwrite
unset KEY
```

## Tables

Two tables with string keys. Change the names with `SENTINEL_REAL_TABLE` and `SENTINEL_SIM_TABLE`.

```bash
aws dynamodb create-table --region us-east-1 --table-name sentinel-real --billing-mode PAY_PER_REQUEST \
  --attribute-definitions AttributeName=PK,AttributeType=S AttributeName=SK,AttributeType=S \
    AttributeName=GSI1PK,AttributeType=S AttributeName=GSI1SK,AttributeType=S \
  --key-schema AttributeName=PK,KeyType=HASH AttributeName=SK,KeyType=RANGE \
  --global-secondary-indexes \
    'IndexName=GSI1,KeySchema=[{AttributeName=GSI1PK,KeyType=HASH},{AttributeName=GSI1SK,KeyType=RANGE}],Projection={ProjectionType=ALL}'
```

```bash
aws dynamodb create-table --region us-east-1 --table-name sentinel-sim --billing-mode PAY_PER_REQUEST \
  --attribute-definitions AttributeName=PK,AttributeType=S AttributeName=SK,AttributeType=S \
    AttributeName=GSI1PK,AttributeType=S AttributeName=GSI1SK,AttributeType=S \
    AttributeName=GSI2PK,AttributeType=S AttributeName=GSI2SK,AttributeType=S \
  --key-schema AttributeName=PK,KeyType=HASH AttributeName=SK,KeyType=RANGE \
  --global-secondary-indexes \
    'IndexName=GSI1,KeySchema=[{AttributeName=GSI1PK,KeyType=HASH},{AttributeName=GSI1SK,KeyType=RANGE}],Projection={ProjectionType=ALL}' \
    'IndexName=GSI2,KeySchema=[{AttributeName=GSI2PK,KeyType=HASH},{AttributeName=GSI2SK,KeyType=RANGE}],Projection={ProjectionType=ALL}'
```

Then:

```bash
pigeon health --format telegram
```

## Permissions

For a role that runs `pigeon`: `ssm:GetParameter` on `parameter/my/keys/*`, and `GetItem`, `PutItem`, `UpdateItem`, `Query` and `DescribeTable` in `dynamodb:` on both tables and their indexes (`table/<name>/index/*`).

## Item layouts

Every item has a `type` and a `created_at`. Keys are strings.

| Type | Table | PK | SK | Indexes |
| --- | --- | --- | --- | --- |
| TRADE | real | `TRADE#{SYM}` | `{ts}#{trade_id}` | GSI1: `SYM#{SYM}` / `{ts}` |
| POSITION | real | `POS` | `{SYM}` | GSI1: `SYM#{SYM}` / `POS` |
| META | real | `META` | `BASELINE` | none |
| PRED (a prediction) | sim | `PRED#{date}` | `{ts}#{SYM}#{arm}` | GSI1: `SYM#{SYM}` / `{ts}`; GSI2 while not graded: `OPEN` / `{due_at}` |
| PRED (a watch, with a `watch` map) | sim | `PRED#{date}` | `{ts}#{SYM}#chat` | GSI1: `SYM#{SYM}` / `{ts}`; GSI2 while active: `WATCH` / `{ts}` |
