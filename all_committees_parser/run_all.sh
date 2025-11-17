#!/bin/bash

# Шлях до нашого віртуального середовища
VENV_PATH="../agrarian_committee_parser/venv/bin/activate"

echo "--- Активація віртуального середовища ---"
source "$VENV_PATH"

# Цикл, який знаходить і запускає всі парсери в цій папці
for parser_script in *_parser.py; do
    if [ "$parser_script" != "template_parser.py" ]; then
        echo ""
        echo "====================================================="
        echo "ЗАПУСК СКРИПТА: $parser_script"
        echo "====================================================="
        python "$parser_script"
        echo "--- ЗАВЕРШЕНО: $parser_script ---"
        echo ""
    fi
done

echo "*****************************************************"
echo "УСІ СКРИПТИ ЗАВЕРШИЛИ РОБОТУ!"
echo "*****************************************************"

# Деактивація середовища
deactivate
