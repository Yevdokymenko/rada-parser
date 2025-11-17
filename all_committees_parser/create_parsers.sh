#!/bin/bash

# Перевіряємо, чи існує шаблон
if [ ! -f "template_parser.py" ]; then
    echo "Помилка: Файл шаблону template_parser.py не знайдено! Спочатку створіть його."
    exit 1
fi

# Визначаємо список комітетів
declare -A committees
committees=(
    ["agrar"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5275?current=1"
    ["anticorruption"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5276?current=1"
    ["budget"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5277?current=1"
    ["humanitarian"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5278?current=1"
    ["ecological"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5279?current=1"
    ["economic_dev"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5280?current=1"
    ["energy"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5281?current=1"
    ["health"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5282?current=1"
    ["foreign_policy"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5283?current=1"
    ["eu_integration"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/7499?current=1"
    ["youth_sport"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5285?current=1"
    ["national_security"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5286?current=1"
    ["state_building"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5287?current=1"
    ["education"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5288?current=1"
    ["human_rights"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/7682?current=1"
    ["legal_policy"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5290?current=1"
    ["law_enforcement"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5291?current=1"
    ["rules"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5292?current=1"
    ["freedom_speech"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5293?current=1"
    ["social_policy"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5294?current=1"
    ["transport"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5295?current=1"
    ["finance"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5296?current=1"
    ["digital_transformation"]="https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5297?current=1"
)

echo "Створення 23 парсерів..."

# Цикл по комітетам
for name in "${!committees[@]}"; do
    url=${committees[$name]}
    new_filename="${name}_parser.py"
    
    # Копіюємо шаблон
    cp template_parser.py "$new_filename"
    
    # Замінюємо URL
    # Використовуємо # як роздільник, щоб уникнути конфлікту зі слешами в URL
    sed -i "s#COMMITTEE_URL = \"\"#COMMITTEE_URL = \"$url\"#" "$new_filename"
    
    echo "Створено: $new_filename"
done

echo "Всі парсери успішно створено!"
