# Маяк — мониторинг Linux-серверов

Учебный проект, в котором можно нагрузить Ubuntu-сервер, увидеть изменения на графиках и получить уведомление об аварии. Конфигурация хранится в Git: сбор метрик, дашборд, алерты и развёртывание через Ansible.

**Стек:** Ubuntu, Ansible, Docker Compose, Node Exporter, Prometheus, Grafana, Thanos, MinIO, Alertmanager, Gmail SMTP.

## Как это работает

Два Prometheus независимо собирают одни и те же метрики Node Exporter. У каждого собственный Sidecar, который отправляет закрытые блоки метрик в MinIO. Grafana обращается к Thanos Query: он объединяет текущие и архивные данные, убирая дубли реплик.

```mermaid
flowchart LR
  N[Ubuntu / Node Exporter] -->|метрики| A[Prometheus A]
  N -->|метрики| B[Prometheus B]
  A --- SA[Sidecar A]
  B --- SB[Sidecar B]
  SA -->|блоки| M[MinIO]
  SB -->|блоки| M
  SG[Store Gateway] -->|чтение архива| M
  C[Compactor] -->|уплотнение и очистка| M
  Q[Thanos Query] --> SA
  Q --> SB
  Q --> SG
  G[Grafana] -->|запросы| Q
  A -->|алерты| AM[Alertmanager]
  B -->|алерты| AM
  AM -->|SMTP| E[Почта]
```

Стрелки «метрики» показывают передачу данных: технически Prometheus сам опрашивает Node Exporter по HTTP.

## Что реализовано

- Подготовка Ubuntu через Ansible: Node Exporter, stress-ng и сервис systemd.
- Дашборд CPU, RAM, корневой файловой системы и доступности экспортера.
- Два Prometheus и дедупликация реплик в Thanos Query.
- Архив в S3-совместимом MinIO и чтение через Store Gateway.
- Compactor: хранение исходных данных 7 дней, данных с разрешением 5 минут — 30 дней, 1 час — 90 дней; задержка удаления 48 часов.
- Алерты высокой загрузки CPU и недоступности экспортера; уведомления FIRING/RESOLVED через Gmail.
- Скрипты проверки отказа реплики, чтения архива, очистки и почтовой доставки.

Две реплики защищают сбор метрик от отказа одного Prometheus. Весь стенд работает на одном Docker-хосте; Query, MinIO, Grafana и Alertmanager одиночные. Это не отказоустойчивая платформа из нескольких серверов.

## Статус

Локальный вариант на macOS ARM64 с Ubuntu в Multipass проверен, включая отказ реплики и очистку тестового архива.

**Установка всего стека на отдельную Ubuntu-ВМ пока не проверена до конца.** На тестовой Ubuntu 26.04 установлены зависимости и Node Exporter, перенесены файлы и созданы настройки. Остановились на первой сборке MinIO; контейнеры стека ещё не запущены. Buildx установлен, но повторный запуск после этого не выполнен. Точная точка продолжения — в [руководстве](GUIDE.md#точка-остановки-7-декабря-2026).

## Скачать

```bash
git clone https://github.com/Chernomor-Tactics/mayak-monitoring.git
cd mayak-monitoring
```

Команды ниже относятся к рабочей копии с обновлённым установщиком. Эти изменения ещё не опубликованы в GitHub; до публикации клонирование может дать предыдущую версию.

## Локальный запуск на Mac

Нужны Docker Desktop, Python 3.14, Multipass и SSH-ключ. Для Docker желательно выделить не менее 6 ГиБ RAM; первая сборка MinIO требует интернета и дополнительного места.

1. Подготовить Ubuntu-ВМ с 2 CPU, 1 ГиБ RAM и Node Exporter через Ansible.
2. Указать её адрес и запустить стек:

```bash
python3 scripts/configure.py VM_IPV4
bash scripts/up.sh
```

Подробная подготовка ВМ и SSH приведена в [руководстве](GUIDE.md).

| Сервис | Адрес на Docker-хосте |
|---|---|
| Grafana | http://127.0.0.1:3000/d/linux-lab |
| Prometheus A / B | http://127.0.0.1:9090 / http://127.0.0.1:9091 |
| Thanos Query | http://127.0.0.1:10904 |
| Alertmanager | http://127.0.0.1:9093 |
| MinIO console | http://127.0.0.1:9001 |

Grafana: логин `admin`, пароль `GRAFANA_ADMIN_PASSWORD` из локального `.env`. Переменная задаёт начальный пароль: её изменение не сбрасывает пароль существующей базы Grafana.

## Установка на Ubuntu-сервер

Новый способ установки: Ansible с Mac переносит файлы в `/opt/mayak`, ставит зависимости, создаёт независимые настройки и запускает Compose. Серверу нужно минимум 4 ГиБ RAM, для первой сборки предпочтительно 6 ГиБ. Пользователь SSH должен иметь sudo.

```bash
cp ansible/inventory.ini.example ansible/inventory.ini
# Указать адреса, пользователя и SSH-ключ в inventory.
bash scripts/install.sh ansible/inventory.ini --ask-become-pass
```

Группы `monitoring_servers` и `monitoring_targets` задают сервер стека и наблюдаемые машины. Один хост может входить в обе группы. При NAT адрес SSH и адрес экспортера для Prometheus могут различаться: для второго используется `mayak_exporter_address`.

Серверные порты привязаны к loopback. Для доступа с Mac нужен SSH-туннель; пример и ограничения установки — в [руководстве](GUIDE.md).

## Нагрузка и проверки

```bash
bash scripts/load.sh cpu
bash scripts/load.sh memory
bash scripts/load.sh disk
python3 scripts/check-ha.py
python3 scripts/check-archive.py
.venv/bin/python scripts/check-retention.py
```

`load.sh` рассчитан на Multipass. Для удалённой ВМ нагрузку запускают по SSH. Проверки HA и архива временно меняют состояние сервисов и восстанавливают его при штатном завершении.

## Почтовые уведомления

```bash
python3 scripts/configure-alerts.py --sender YOUR_ADDRESS@gmail.com
# Ввести пароль приложения Google, а не пароль аккаунта.
docker compose up -d --force-recreate alertmanager
python3 scripts/test-email.py
```

Получатель по умолчанию совпадает с отправителем; другой задаётся через `--recipient`. Настройки хранятся в `.local/alertmanager/`, исключённой из Git. Без настройки почты Alertmanager работает без внешних уведомлений. Установщик по умолчанию не переносит Gmail-настройки с Mac.

## Хранение и остановка

```bash
docker compose stop
# Продолжить:
bash scripts/up.sh
```

Локальная история каждого Prometheus ограничена 6 часами и 256 MB; WAL и служебные данные могут занимать больше. Архив очищается Compactor по возрасту блоков, а не по общему лимиту диска. MinIO на том же хосте не заменяет резервную копию.

Не используй `down -v` для обычной остановки: он удаляет управляемые Compose тома. Внешние тома остаются, поэтому команда также не является полным сбросом стенда. Не публикуй `.env`, `.local/` и полный вывод `docker compose config`; для проверки используй `docker compose config --quiet`.

## Файлы

| Путь | Назначение |
|---|---|
| `compose.yaml` | Сервисы, порты, тома, лимиты и хранение |
| `ansible/` | Подготовка целей и установка сервера |
| `prometheus/` | Сбор метрик, цели и правила алертов |
| `grafana/` | Источник данных и дашборд |
| `docker/minio/Dockerfile` | Сборка MinIO из закреплённого исходного кода |
| `scripts/` | Настройка, запуск и проверки |
| `GUIDE.md` | Пошаговое руководство и точка продолжения |

Двухминутные блоки выбраны для быстрой демонстрации. Для постоянной эксплуатации нужны расчёт ресурсов, резервное копирование, защита соединений и проверка сценариев отказа всего хоста.
