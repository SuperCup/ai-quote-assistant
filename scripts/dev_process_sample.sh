#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EMAIL_PATH="${1:?Usage: scripts/dev_process_sample.sh /path/to/mail.eml}"
TEMPLATE_DIR="${2:-/Users/luffy/Desktop/同步空间/自动化项目管理/产品科目模板}"

cd "$PROJECT_DIR"
quote-assistant process-email "$EMAIL_PATH" --subject-template-dir "$TEMPLATE_DIR"
