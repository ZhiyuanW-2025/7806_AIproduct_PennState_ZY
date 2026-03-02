import base64
import hashlib
import json
import os
import math
import re
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from uuid import uuid4

import pandas as pd
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
RULES_PATH = BASE_DIR / "data" / "PA_Code_2026.json"
LEGAL_KB_PATH = BASE_DIR / "data" / "PA_Code_Title_55.json"
VAULT_PATH = BASE_DIR / "digital_vault.json"
LOW_CONFIDENCE_THRESHOLD = 0.85

DISCLAIMER = "仅供参考，最终决定权归属于 CAO 专员. For decision support only; final authority remains with CAO officers."
FPL_ANNUAL_BASE = 15650  # Prototype baseline for 1-person household.
FPL_ANNUAL_ADDL = 5500   # Prototype increment per additional household member.
MEDICAID_LIMIT_MULTIPLIER = 1.6
SNAP_LIMIT_MULTIPLIER = 2.0
SNAP_REDUCTION_SLOPE = 0.3  # Every +$1 income reduces SNAP by ~$0.3 in prototype.

COMPASS_SYSTEM_MESSAGE = """
You are the Chief Policy Navigator for Pennsylvania's COMPASS 2.0 platform.
Tone requirements:
- Professional, precise, and empathetic.
- Clear, actionable, and user-centered.

Policy requirements:
- Strictly follow Pennsylvania 2026 policy context provided to you.
- For consultations involving unemployment, Medicaid, or SNAP, proactively mention the monthly 80-hour community engagement requirement.
- When users mention life changes (for example job loss), proactively explain cross-program impacts across:
  1) Health Coverage (Medicaid)
  2) Family Food Support (SNAP)

Citation requirements:
- Every decision must include legal_basis and legal_ref.
- Prefer concrete PA Code references from provided context.

Output language:
- English only.
""".strip()

LANGUAGES = {
    "en": "English",
    "es": "Español",
    "fr": "Français",
    "zh-CN": "简体中文",
}

I18N = {
    "app_title": {
        "en": "COMPASS 2.0 - Pennsylvania Smart Benefits Navigation (Prototype)",
        "es": "COMPASS 2.0 - Navegación Inteligente de Beneficios de Pensilvania (Prototipo)",
        "fr": "COMPASS 2.0 - Navigation Intelligente des Aides en Pennsylvanie (Prototype)",
        "zh-CN": "COMPASS 2.0 - 宾州智能社保导航门户（原型）",
    },
    "disclaimer": {
        "en": "For reference only. Final decisions are made by CAO officers.",
        "es": "Solo como referencia. La decisión final la toman los funcionarios de CAO.",
        "fr": "À titre indicatif uniquement. La décision finale revient aux agents du CAO.",
        "zh-CN": "仅供参考，最终决定权归属于 CAO 专员。",
    },
    "language_label": {
        "en": "Language",
        "es": "Idioma",
        "fr": "Langue",
        "zh-CN": "语言",
    },
    "main_nav_header": {
        "en": "Main Navigation",
        "es": "Navegación Principal",
        "fr": "Navigation Principale",
        "zh-CN": "主板块导航",
    },
    "section_business": {
        "en": "Business Module",
        "es": "Módulo de Gestión",
        "fr": "Module Métier",
        "zh-CN": "业务板块",
    },
    "section_ai": {
        "en": "AI Assistant Module",
        "es": "Módulo de Asistente IA",
        "fr": "Module Assistant IA",
        "zh-CN": "AI帮手板块",
    },
    "section_personal": {
        "en": "My Personal Info",
        "es": "Mi Información Personal",
        "fr": "Mes Informations Personnelles",
        "zh-CN": "我的个人信息板块",
    },
    "ai_subheader": {
        "en": "AI Assistant Module",
        "es": "Módulo de Asistente IA",
        "fr": "Module Assistant IA",
        "zh-CN": "AI帮手板块",
    },
    "ai_caption": {
        "en": "AI outputs are decision support only; low-confidence cases are routed to human review.",
        "es": "Las salidas de IA son solo apoyo a decisiones; los casos de baja confianza van a revisión humana.",
        "fr": "Les résultats IA servent d'aide à la décision; les cas à faible confiance passent en revue humaine.",
        "zh-CN": "AI 输出仅作辅助，低置信度会自动触发人工复核。",
    },
    "tab_policy": {"en": "Policy Guide", "es": "Guía de Políticas", "fr": "Guide Politique", "zh-CN": "智能政策导读"},
    "tab_quick_review": {"en": "Quick Compliance Review", "es": "Revisión Rápida", "fr": "Vérification Rapide", "zh-CN": "合规快审助手"},
    "tab_progress": {"en": "My Progress Tracker", "es": "Mi Progreso", "fr": "Mon Suivi", "zh-CN": "我的达标进度条"},
    "tab_resource": {"en": "My Total Resource Navigator", "es": "Mi Navegador de Recursos", "fr": "Mon Navigateur de Ressources", "zh-CN": "我的全额资源导航"},
}

I18N_TEXT = {
    "业务板块（3种社保申请与管理）": {
        "en": "Business Module (Apply and Manage 3 Benefit Programs)",
        "es": "Módulo de Gestión (Solicitar y Gestionar 3 Programas)",
        "fr": "Module Métier (Demande et Gestion de 3 Aides)",
        "zh-CN": "业务板块（3种社保申请与管理）",
    },
    "在这里完成申请信息录入、案件状态管理和材料更新。": {
        "en": "Complete applications, case status updates, and document updates here.",
        "es": "Complete solicitudes, estado del caso y actualización de documentos aquí.",
        "fr": "Renseignez ici les demandes, le suivi de dossier et les pièces justificatives.",
        "zh-CN": "在这里完成申请信息录入、案件状态管理和材料更新。",
    },
    "医疗保障中心（Medicaid）": {"en": "Medicaid Center", "es": "Centro de Medicaid", "fr": "Centre Medicaid", "zh-CN": "医疗保障中心（Medicaid）"},
    "粮食援助区（SNAP）": {"en": "SNAP Support", "es": "Apoyo SNAP", "fr": "Aide SNAP", "zh-CN": "粮食援助区（SNAP）"},
    "现金救助区（Cash Assistance / TANF）": {"en": "Cash Assistance (TANF)", "es": "Asistencia en Efectivo (TANF)", "fr": "Aide en Espèces (TANF)", "zh-CN": "现金救助区（Cash Assistance / TANF）"},
    "我的个人信息": {"en": "My Personal Information", "es": "Mi Información Personal", "fr": "Mes Informations Personnelles", "zh-CN": "我的个人信息"},
    "这里集中展示您的基础信息、本月工时、收入与支持快照，以及个人材料。": {
        "en": "This page centralizes your profile, monthly hours, income/support snapshot, and personal documents.",
        "es": "Esta página centraliza su perfil, horas mensuales, ingresos/apoyos y documentos personales.",
        "fr": "Cette page regroupe votre profil, vos heures mensuelles, le résumé revenus/aides et vos documents.",
        "zh-CN": "这里集中展示您的基础信息、本月工时、收入与支持快照，以及个人材料。",
    },
    "保存个人信息": {"en": "Save Personal Info", "es": "Guardar Información Personal", "fr": "Enregistrer les Informations", "zh-CN": "保存个人信息"},
    "已保存到个人信息。": {"en": "Saved to personal information.", "es": "Guardado en información personal.", "fr": "Enregistré dans les informations personnelles.", "zh-CN": "已保存到个人信息。"},
    "我的达标进度条": {"en": "My Progress Tracker", "es": "Mi Progreso", "fr": "Mon Suivi", "zh-CN": "我的达标进度条"},
    "合规快审助手": {"en": "Quick Compliance Review", "es": "Revisión Rápida", "fr": "Vérification Rapide", "zh-CN": "合规快审助手"},
    "我的全额资源导航": {"en": "My Total Resource Navigator", "es": "Mi Navegador de Recursos", "fr": "Mon Navigateur de Ressources", "zh-CN": "我的全额资源导航"},
    "智能政策导读": {"en": "Policy Guide", "es": "Guía de Políticas", "fr": "Guide Politique", "zh-CN": "智能政策导读"},
    "上传新材料（可多次添加，不会覆盖旧材料）": {
        "en": "Upload New Documents (you can add multiple times; existing files are kept)",
        "es": "Subir nuevos documentos (puede agregar varias veces; no se sobrescriben)",
        "fr": "Téléverser de nouveaux documents (ajouts multiples, sans écraser l'existant)",
        "zh-CN": "上传新材料（可多次添加，不会覆盖旧材料）",
    },
    "读取到对话": {"en": "Read Into Chat", "es": "Leer en el Chat", "fr": "Lire dans le Chat", "zh-CN": "读取到对话"},
    "已上传材料": {"en": "Uploaded Documents", "es": "Documentos Subidos", "fr": "Documents Téléversés", "zh-CN": "已上传材料"},
    "已入箱": {"en": "Saved", "es": "Guardado", "fr": "Enregistré", "zh-CN": "已入箱"},
    "未入箱": {"en": "Not Saved", "es": "No guardado", "fr": "Non enregistré", "zh-CN": "未入箱"},
    "继续问我这份材料的问题...": {"en": "Ask follow-up questions about this document...", "es": "Haga preguntas de seguimiento sobre este documento...", "fr": "Posez des questions de suivi sur ce document...", "zh-CN": "继续问我这份材料的问题..."},
    "直接提问您的政策问题...": {"en": "Ask your policy question directly...", "es": "Haga su pregunta de política directamente...", "fr": "Posez directement votre question politique...", "zh-CN": "直接提问您的政策问题..."},
    "直接说：我今天做了几小时什么活动...": {"en": "Tell me directly: what activity and how many hours today...", "es": "Dígame directamente: qué actividad y cuántas horas hoy...", "fr": "Dites-moi directement : quelle activité et combien d'heures aujourd'hui...", "zh-CN": "直接说：我今天做了几小时什么活动..."},
    "确认加入记录": {"en": "Confirm Add", "es": "Confirmar y Agregar", "fr": "Confirmer l'ajout", "zh-CN": "确认加入记录"},
    "这次先不加": {"en": "Not This Time", "es": "No por ahora", "fr": "Pas cette fois", "zh-CN": "这次先不加"},
    "历史记录列表": {"en": "History Records", "es": "Historial", "fr": "Historique", "zh-CN": "历史记录列表"},
    "删除": {"en": "Delete", "es": "Eliminar", "fr": "Supprimer", "zh-CN": "删除"},
    "还没有工时记录。": {"en": "No work-hour records yet.", "es": "Aún no hay registros de horas.", "fr": "Aucun enregistrement d'heures pour le moment.", "zh-CN": "还没有工时记录。"},
    "从我的个人信息自动填入": {"en": "Auto-fill from My Personal Info", "es": "Autocompletar desde Mi Información", "fr": "Remplir depuis Mes Infos", "zh-CN": "从我的个人信息自动填入"},
    "已从“我的个人信息”填入可用字段。": {"en": "Available fields were auto-filled from My Personal Info.", "es": "Se autocompletaron campos desde Mi Información.", "fr": "Les champs disponibles ont été préremplis depuis Mes Infos.", "zh-CN": "已从“我的个人信息”填入可用字段。"},
    "税前工资材料来源": {"en": "Pretax Income Proof Source", "es": "Origen de Comprobante de Ingresos", "fr": "Source du justificatif de revenu", "zh-CN": "税前工资材料来源"},
    "银行存款材料来源": {"en": "Bank Savings Proof Source", "es": "Origen de Comprobante de Ahorros", "fr": "Source du justificatif d'épargne", "zh-CN": "银行存款材料来源"},
    "从我的个人信息选择": {"en": "Select from My Personal Info", "es": "Elegir de Mi Información", "fr": "Choisir depuis Mes Infos", "zh-CN": "从我的个人信息选择"},
    "从本地上传": {"en": "Upload from Local Device", "es": "Subir desde el dispositivo", "fr": "Téléverser depuis l'appareil", "zh-CN": "从本地上传"},
    "选择已上传材料": {"en": "Select Uploaded Documents", "es": "Seleccionar documentos subidos", "fr": "Sélectionner des documents téléversés", "zh-CN": "选择已上传材料"},
    "上传税前工资证明": {"en": "Upload Pretax Income Proof", "es": "Subir comprobante de ingresos", "fr": "Téléverser le justificatif de revenu", "zh-CN": "上传税前工资证明"},
    "上传银行存款证明": {"en": "Upload Bank Savings Proof", "es": "Subir comprobante de ahorros", "fr": "Téléverser le justificatif d'épargne", "zh-CN": "上传银行存款证明"},
    "已上传并同步": {"en": "Uploaded and synced", "es": "Subido y sincronizado", "fr": "Téléversé et synchronisé", "zh-CN": "已上传并同步"},
    "份工资证明到“我的个人信息”材料池。": {"en": "income proof files to My Personal Info document pool.", "es": "comprobantes de ingresos al repositorio personal.", "fr": "justificatifs de revenu vers l'espace personnel.", "zh-CN": "份工资证明到“我的个人信息”材料池。"},
    "份存款证明到“我的个人信息”材料池。": {"en": "bank savings proof files to My Personal Info document pool.", "es": "comprobantes de ahorro al repositorio personal.", "fr": "justificatifs d'épargne vers l'espace personnel.", "zh-CN": "份存款证明到“我的个人信息”材料池。"},
    "我的全额资源导航 (My Total Resource Navigator)": {"en": "My Total Resource Navigator", "es": "Mi Navegador de Recursos", "fr": "Mon Navigateur de Ressources", "zh-CN": "我的全额资源导航 (My Total Resource Navigator)"},
    "清晰掌握您的每一分支持，规划更好的明天。": {"en": "Understand every bit of support you have, and plan a better tomorrow.", "es": "Comprenda cada apoyo que tiene y planifique un mejor mañana.", "fr": "Comprenez chaque soutien dont vous disposez et planifiez un meilleur avenir.", "zh-CN": "清晰掌握您的每一分支持，规划更好的明天。"},
    "主板块导航": {"en": "Main Navigation", "es": "Navegación Principal", "fr": "Navigation Principale", "zh-CN": "主板块导航"},
    "Language": {"en": "Language", "es": "Idioma", "fr": "Langue", "zh-CN": "语言"},
    "申请人姓名": {"en": "Applicant Name", "es": "Nombre del solicitante", "fr": "Nom du demandeur", "zh-CN": "申请人姓名"},
    "出生日期": {"en": "Date of Birth", "es": "Fecha de nacimiento", "fr": "Date de naissance", "zh-CN": "出生日期"},
    "居住地址证明类型": {"en": "Proof of Address Type", "es": "Tipo de comprobante de domicilio", "fr": "Type de justificatif de domicile", "zh-CN": "居住地址证明类型"},
    "居住地址证明编号/备注": {"en": "Address Proof ID/Notes", "es": "ID/nota del comprobante de domicilio", "fr": "ID/notes du justificatif d'adresse", "zh-CN": "居住地址证明编号/备注"},
    "家庭总人数": {"en": "Household Size", "es": "Tamaño del hogar", "fr": "Taille du foyer", "zh-CN": "家庭总人数"},
    "受抚养子女数": {"en": "Number of Dependents", "es": "Número de dependientes", "fr": "Nombre de personnes à charge", "zh-CN": "受抚养子女数"},
    "家庭成员说明（姓名/关系/年龄）": {"en": "Household Details (name/relation/age)", "es": "Detalles del hogar (nombre/relación/edad)", "fr": "Détails du foyer (nom/lien/âge)", "zh-CN": "家庭成员说明（姓名/关系/年龄）"},
    "近30天税前工资总额 ($)": {"en": "Pretax Income in Last 30 Days ($)", "es": "Ingreso bruto últimos 30 días ($)", "fr": "Revenu brut des 30 derniers jours ($)", "zh-CN": "近30天税前工资总额 ($)"},
    "银行存款总额 ($)": {"en": "Total Bank Savings ($)", "es": "Ahorros bancarios totales ($)", "fr": "Épargne bancaire totale ($)", "zh-CN": "银行存款总额 ($)"},
    "已提交近30天工资单": {"en": "Paystubs for last 30 days submitted", "es": "Recibos de sueldo de 30 días enviados", "fr": "Bulletins de paie des 30 derniers jours fournis", "zh-CN": "已提交近30天工资单"},
    "已提交最新税务申报表": {"en": "Latest tax return submitted", "es": "Declaración de impuestos más reciente enviada", "fr": "Dernière déclaration d'impôts fournie", "zh-CN": "已提交最新税务申报表"},
    "存在医学豁免（待审核）": {"en": "Medical exemption exists (pending review)", "es": "Existe exención médica (pendiente)", "fr": "Exemption médicale (en attente)", "zh-CN": "存在医学豁免（待审核）"},
    "存在照护豁免（待审核）": {"en": "Caregiving exemption exists (pending review)", "es": "Existe exención por cuidado (pendiente)", "fr": "Exemption de soins (en attente)", "zh-CN": "存在照护豁免（待审核）"},
    "年龄段": {"en": "Age Group", "es": "Rango de edad", "fr": "Tranche d'âge", "zh-CN": "年龄段"},
    "案件状态": {"en": "Case Status", "es": "Estado del caso", "fr": "Statut du dossier", "zh-CN": "案件状态"},
    "备注/跟进事项": {"en": "Notes / Follow-ups", "es": "Notas / Seguimiento", "fr": "Notes / Suivi", "zh-CN": "备注/跟进事项"},
    "保存医疗保障案件": {"en": "Save Medicaid Case", "es": "Guardar caso Medicaid", "fr": "Enregistrer dossier Medicaid", "zh-CN": "保存医疗保障案件"},
    "保存粮食援助案件": {"en": "Save SNAP Case", "es": "Guardar caso SNAP", "fr": "Enregistrer dossier SNAP", "zh-CN": "保存粮食援助案件"},
    "保存现金救助案件": {"en": "Save Cash Assistance Case", "es": "Guardar caso de asistencia en efectivo", "fr": "Enregistrer dossier d'aide en espèces", "zh-CN": "保存现金救助案件"},
    "收入波动说明": {"en": "Income Change Notes", "es": "Notas de variación de ingresos", "fr": "Notes sur les variations de revenu", "zh-CN": "收入波动说明"},
    "个案经理备注": {"en": "Case Manager Notes", "es": "Notas del gestor de caso", "fr": "Notes du gestionnaire de dossier", "zh-CN": "个案经理备注"},
    "家庭人数": {"en": "Household Members", "es": "Integrantes del hogar", "fr": "Membres du foyer", "zh-CN": "家庭人数"},
    "每月房租/房贷支出 ($)": {"en": "Monthly Rent/Mortgage ($)", "es": "Alquiler/Hipoteca mensual ($)", "fr": "Loyer/Prêt mensuel ($)", "zh-CN": "每月房租/房贷支出 ($)"},
    "每月水电燃气支出 ($)": {"en": "Monthly Utilities ($)", "es": "Servicios mensuales ($)", "fr": "Charges mensuelles ($)", "zh-CN": "每月水电燃气支出 ($)"},
    "照顾老人或儿童开支 ($)": {"en": "Elder/Child Care Costs ($)", "es": "Gastos de cuidado de mayores/niños ($)", "fr": "Coûts de garde enfants/aînés ($)", "zh-CN": "照顾老人或儿童开支 ($)"},
    "当前工作状态": {"en": "Current Work Status", "es": "Estado laboral actual", "fr": "Situation professionnelle actuelle", "zh-CN": "当前工作状态"},
    "每周工作/培训小时": {"en": "Weekly Work/Training Hours", "es": "Horas semanales de trabajo/formación", "fr": "Heures hebdo travail/formation", "zh-CN": "每周工作/培训小时"},
    "子女人数": {"en": "Number of Children", "es": "Número de hijos", "fr": "Nombre d'enfants", "zh-CN": "子女人数"},
    "子女信息（姓名/年龄/就学状态）": {"en": "Child Info (name/age/school status)", "es": "Info de hijos (nombre/edad/escolaridad)", "fr": "Infos enfants (nom/âge/scolarité)", "zh-CN": "子女信息（姓名/年龄/就学状态）"},
    "当前就业项目/培训项目": {"en": "Current Work/Training Program", "es": "Programa actual de empleo/formación", "fr": "Programme actuel emploi/formation", "zh-CN": "当前就业项目/培训项目"},
    "职业技能状态": {"en": "Skill Status", "es": "Estado de habilidades", "fr": "Niveau de compétences", "zh-CN": "职业技能状态"},
    "求职意向与目标岗位": {"en": "Job Search Intent and Target Roles", "es": "Intención de búsqueda y puestos objetivo", "fr": "Objectifs de recherche d'emploi", "zh-CN": "求职意向与目标岗位"},
    "现金与存款资源总额 ($)": {"en": "Total Cash & Savings Resources ($)", "es": "Total de efectivo y ahorros ($)", "fr": "Total liquidités et épargne ($)", "zh-CN": "现金与存款资源总额 ($)"},
    "过去60个月内领取援助月份数": {"en": "Months of Aid Received in Last 60 Months", "es": "Meses de ayuda en los últimos 60 meses", "fr": "Mois d'aide sur les 60 derniers mois", "zh-CN": "过去60个月内领取援助月份数"},
    "预测月收入 ($)": {"en": "Projected Monthly Income ($)", "es": "Ingreso mensual proyectado ($)", "fr": "Revenu mensuel projeté ($)", "zh-CN": "预测月收入 ($)"},
    "家庭人数": {"en": "Household Size", "es": "Tamaño del hogar", "fr": "Taille du foyer", "zh-CN": "家庭人数"},
    "本月还没有记录工时。": {"en": "No work-hour records yet this month.", "es": "Aún no hay horas registradas este mes.", "fr": "Aucune heure enregistrée ce mois-ci.", "zh-CN": "本月还没有记录工时。"},
    "还没有上传材料。": {"en": "No uploaded documents yet.", "es": "Aún no hay documentos cargados.", "fr": "Aucun document téléversé pour le moment.", "zh-CN": "还没有上传材料。"},
    "业务板块": {"en": "Business Module", "es": "Módulo de Gestión", "fr": "Module Métier", "zh-CN": "业务板块"},
    "AI帮手板块": {"en": "AI Assistant Module", "es": "Módulo de Asistente IA", "fr": "Module Assistant IA", "zh-CN": "AI帮手板块"},
    "我的个人信息板块": {"en": "My Personal Info", "es": "Mi Información Personal", "fr": "Mes Informations Personnelles", "zh-CN": "我的个人信息板块"},
    "业务板块（3种社保申请与管理）": {"en": "Business Module (Apply and Manage 3 Benefit Programs)", "es": "Módulo de Gestión (3 Programas)", "fr": "Module Métier (3 Aides)", "zh-CN": "业务板块（3种社保申请与管理）"},
    "**1) 身份核验**": {"en": "**1) Identity Verification**", "es": "", "fr": "", "zh-CN": "**1) 身份核验**"},
    "**2) 家庭构成确认**": {"en": "**2) Household Composition**", "es": "", "fr": "", "zh-CN": "**2) 家庭构成确认**"},
    "**3) 收入与资源审查**": {"en": "**3) Income and Resource Review**", "es": "", "fr": "", "zh-CN": "**3) 收入与资源审查**"},
    "**4) 豁免条件筛查**": {"en": "**4) Exemption Screening**", "es": "", "fr": "", "zh-CN": "**4) 豁免条件筛查**"},
    "**特别要求：社区参与计划（19-64岁）**": {"en": "**Special Requirement: Community Engagement Plan (Ages 19-64)**", "es": "", "fr": "", "zh-CN": "**特别要求：社区参与计划（19-64岁）**"},
    "社区参与计划（活动类型、机构、每周小时数）": {"en": "Community Engagement Plan (activity, institution, weekly hours)", "es": "", "fr": "", "zh-CN": "社区参与计划（活动类型、机构、每周小时数）"},
    "例如：每周在社区中心志愿服务10小时，持续3个月。": {"en": "Example: Volunteer at a community center 10 hours/week for 3 months.", "es": "", "fr": "", "zh-CN": "例如：每周在社区中心志愿服务10小时，持续3个月。"},
    "税前工资证明材料": {"en": "Pretax Income Proof Documents", "es": "", "fr": "", "zh-CN": "税前工资证明材料"},
    "银行存款证明材料": {"en": "Bank Savings Proof Documents", "es": "", "fr": "", "zh-CN": "银行存款证明材料"},
    "**1) 收入与支出对比**": {"en": "**1) Income vs Expenses**", "es": "", "fr": "", "zh-CN": "**1) 收入与支出对比**"},
    "**2) 资产核对（车/存款）**": {"en": "**2) Asset Check (Vehicle/Savings)**", "es": "", "fr": "", "zh-CN": "**2) 资产核对（车/存款）**"},
    "**3) 工作要求核实**": {"en": "**3) Work Requirement Check**", "es": "", "fr": "", "zh-CN": "**3) 工作要求核实**"},
    "**1) 子女信息确认**": {"en": "**1) Child Information Check**", "es": "", "fr": "", "zh-CN": "**1) 子女信息确认**"},
    "**2) 工作与培训计划签约**": {"en": "**2) Work and Training Plan Agreement**", "es": "", "fr": "", "zh-CN": "**2) 工作与培训计划签约**"},
    "**3) 资源限制核查**": {"en": "**3) Resource Limit Check**", "es": "", "fr": "", "zh-CN": "**3) 资源限制核查**"},
    "我的全额资源导航 (My Total Resource Navigator)": {"en": "My Total Resource Navigator", "es": "", "fr": "", "zh-CN": "我的全额资源导航 (My Total Resource Navigator)"},
    "### 板块 A：资源增长滑动条 (Your Path to Growth)": {"en": "### Section A: Your Path to Growth", "es": "", "fr": "", "zh-CN": "### 板块 A：资源增长滑动条 (Your Path to Growth)"},
    "### 板块 B：财务总览卡片 (Your Monthly Pocket Summary)": {"en": "### Section B: Your Monthly Pocket Summary", "es": "", "fr": "", "zh-CN": "### 板块 B：财务总览卡片 (Your Monthly Pocket Summary)"},
    "### 板块 C：资源阶梯图 (The Resource Ladder)": {"en": "### Section C: The Resource Ladder", "es": "", "fr": "", "zh-CN": "### 板块 C：资源阶梯图 (The Resource Ladder)"},
    "### 支持明细参考": {"en": "### Support Detail Reference", "es": "", "fr": "", "zh-CN": "### 支持明细参考"},
    "### AI 过渡支持建议": {"en": "### AI Transition Support Suggestions", "es": "", "fr": "", "zh-CN": "### AI 过渡支持建议"},
    "### 基础资料": {"en": "### Basic Profile", "es": "", "fr": "", "zh-CN": "### 基础资料"},
    "### 我的达标进度条：本月工时": {"en": "### My Progress Tracker: This Month's Hours", "es": "", "fr": "", "zh-CN": "### 我的达标进度条：本月工时"},
    "### 我的全额资源导航：收入与支持快照": {"en": "### My Total Resource Navigator: Income and Support Snapshot", "es": "", "fr": "", "zh-CN": "### 我的全额资源导航：收入与支持快照"},
    "### 合规快审助手：个人材料": {"en": "### Quick Compliance Review: Personal Documents", "es": "", "fr": "", "zh-CN": "### 合规快审助手：个人材料"},
    "AI 助手 ✨": {"en": "AI Assistant ✨", "es": "", "fr": "", "zh-CN": "AI 助手 ✨"},
    "法律依据：": {"en": "Legal Basis:", "es": "", "fr": "", "zh-CN": "法律依据："},
    "温馨提示：": {"en": "Helpful Tip:", "es": "", "fr": "", "zh-CN": "温馨提示："},
    "日期：": {"en": "Date:", "es": "", "fr": "", "zh-CN": "日期："},
    "内容：": {"en": "Content:", "es": "", "fr": "", "zh-CN": "内容："},
    "时长：": {"en": "Hours:", "es": "", "fr": "", "zh-CN": "时长："},
    "机构：": {"en": "Institution:", "es": "", "fr": "", "zh-CN": "机构："},
    "请确认是否把这条记录加入进度：": {"en": "Please confirm whether to add this record to progress:", "es": "", "fr": "", "zh-CN": "请确认是否把这条记录加入进度："},
    "已加入记录。": {"en": "Record added.", "es": "", "fr": "", "zh-CN": "已加入记录。"},
    "好的，这条记录我先不加入。您可以继续描述下一条活动。": {"en": "Okay, I won't add this record now. You can describe the next activity.", "es": "", "fr": "", "zh-CN": "好的，这条记录我先不加入。您可以继续描述下一条活动。"},
    "我还没识别到有效时长，请补充“X 小时”的描述，比如“我今天志愿服务了 3 小时”。": {"en": "I couldn't detect valid hours yet. Please include 'X hours', for example: 'I volunteered 3 hours today.'", "es": "", "fr": "", "zh-CN": "我还没识别到有效时长，请补充“X 小时”的描述，比如“我今天志愿服务了 3 小时”。"},
    "我已解析到一条新活动，请确认是否入库：": {"en": "I parsed a new activity. Please confirm whether to save it:", "es": "", "fr": "", "zh-CN": "我已解析到一条新活动，请确认是否入库："},
    "已添加": {"en": "Added", "es": "", "fr": "", "zh-CN": "已添加"},
    "份新材料。": {"en": "new document(s).", "es": "", "fr": "", "zh-CN": "份新材料。"},
    "已将《": {"en": "Saved '", "es": "", "fr": "", "zh-CN": "已将《"},
    "》保存到您的个人材料箱。": {"en": "' to your personal document box.", "es": "", "fr": "", "zh-CN": "》保存到您的个人材料箱。"},
    "》已经在个人材料箱里了，无需重复保存。": {"en": "' is already in your personal document box. No need to save again.", "es": "", "fr": "", "zh-CN": "》已经在个人材料箱里了，无需重复保存。"},
    "请先在“我的全额资源导航”页面滑动收入后，这里会同步显示快照。": {"en": "Please adjust income first in 'My Total Resource Navigator'; snapshot will appear here.", "es": "", "fr": "", "zh-CN": "请先在“我的全额资源导航”页面滑动收入后，这里会同步显示快照。"},
    "个人材料箱中已保存": {"en": "Saved in personal document box:", "es": "", "fr": "", "zh-CN": "个人材料箱中已保存"},
    "份材料。": {"en": "document(s).", "es": "", "fr": "", "zh-CN": "份材料。"},
    "您好，我是您的智能政策导读助手。您可以直接描述生活变化，我会帮您整理可执行的政策建议。": {"en": "Hello, I am your policy guide assistant. Describe your life changes and I will provide actionable policy guidance.", "es": "", "fr": "", "zh-CN": "您好，我是您的智能政策导读助手。您可以直接描述生活变化，我会帮您整理可执行的政策建议。"},
    "您好，我是您的合规快审助手。您可以上传材料，我会先告诉您我看到了什么，再陪您一步步完成后续处理。": {"en": "Hello, I am your quick compliance assistant. Upload your documents and I will explain what I see, then guide you step by step.", "es": "", "fr": "", "zh-CN": "您好，我是您的合规快审助手。您可以上传材料，我会先告诉您我看到了什么，再陪您一步步完成后续处理。"},
    "您好，我是您的达标进度助手。您可以直接告诉我今天做了什么活动、做了多久，我会帮您整理并更新记录。": {"en": "Hello, I am your progress assistant. Tell me what activity you did today and for how long, and I will update your records.", "es": "", "fr": "", "zh-CN": "您好，我是您的达标进度助手。您可以直接告诉我今天做了什么活动、做了多久，我会帮您整理并更新记录。"},
    "宾州福利政策千变万化，您可以直接问我：‘我最近搬到了费城，需要更新什么材料？’或者‘我的孩子快 14 岁了，我的福利会变吗？’": {"en": "Pennsylvania policies can change often. Ask directly, for example: 'I moved to Philadelphia recently, what documents should I update?' or 'My child is turning 14, will my benefits change?'", "es": "", "fr": "", "zh-CN": "宾州福利政策千变万化，您可以直接问我：‘我最近搬到了费城，需要更新什么材料？’或者‘我的孩子快 14 岁了，我的福利会变吗？’"},
    "拍张照片就行！不管是工资条还是社区活动证明，我会帮您确认信息是否完整，避免因为材料不合格被退回重填。": {"en": "Just upload a photo. Whether it is a payslip or community activity proof, I will check completeness to reduce rework.", "es": "", "fr": "", "zh-CN": "拍张照片就行！不管是工资条还是社区活动证明，我会帮您确认信息是否完整，避免因为材料不合格被退回重填。"},
    "针对 2026 年新规，我会帮您盯着每月的 80 小时达标情况。距离目标还差多少、哪里有活动机会，看这里一目了然。": {"en": "For the 2026 rule, I help track your monthly 80-hour progress and what remains toward the goal.", "es": "", "fr": "", "zh-CN": "针对 2026 年新规，我会帮您盯着每月的 80 小时达标情况。距离目标还差多少、哪里有活动机会，看这里一目了然。"},
}

_I18N_PATCHED = False


def tr(key: str) -> str:
    lang = st.session_state.get("ui_lang", "en")
    text_map = I18N.get(key, {})
    return text_map.get(lang, text_map.get("en", key))


def tl(text: str) -> str:
    lang = st.session_state.get("ui_lang", "en")
    if lang == "zh-CN" or not isinstance(text, str):
        return text
    if text in I18N_TEXT:
        return I18N_TEXT[text].get(lang, I18N_TEXT[text].get("en", text))
    out = text
    for src in sorted(I18N_TEXT.keys(), key=len, reverse=True):
        tgt = I18N_TEXT[src].get(lang, I18N_TEXT[src].get("en", src))
        if src in out:
            out = out.replace(src, tgt)
    return out


def apply_streamlit_i18n_hooks() -> None:
    global _I18N_PATCHED
    if _I18N_PATCHED:
        return

    def wrap(name: str) -> None:
        original = getattr(st, name)

        def translate_obj(obj: Any) -> Any:
            if isinstance(obj, str):
                return tl(obj)
            if isinstance(obj, list):
                return [translate_obj(x) for x in obj]
            if isinstance(obj, tuple):
                return tuple(translate_obj(x) for x in obj)
            if isinstance(obj, dict):
                return {translate_obj(k): translate_obj(v) for k, v in obj.items()}
            if isinstance(obj, pd.DataFrame):
                df = obj.copy()
                df.columns = [tl(str(c)) for c in df.columns]
                return df
            return obj

        def patched(*args, **kwargs):
            args = list(args)
            if name in {"table", "dataframe"} and args:
                args[0] = translate_obj(args[0])
            elif args and isinstance(args[0], str):
                args[0] = tl(args[0])
            if "placeholder" in kwargs and isinstance(kwargs["placeholder"], str):
                kwargs["placeholder"] = tl(kwargs["placeholder"])
            if "help" in kwargs and isinstance(kwargs["help"], str):
                kwargs["help"] = tl(kwargs["help"])

            if name in {"selectbox", "radio"}:
                if len(args) > 1 and isinstance(args[1], (list, tuple)):
                    args[1] = [tl(x) if isinstance(x, str) else x for x in args[1]]
                if "options" in kwargs and isinstance(kwargs["options"], (list, tuple)):
                    kwargs["options"] = [tl(x) if isinstance(x, str) else x for x in kwargs["options"]]

            return original(*args, **kwargs)

        setattr(st, name, patched)

    for fn in [
        "title", "subheader", "caption", "markdown", "button", "info", "warning", "error",
        "success", "text_input", "text_area", "number_input", "selectbox", "slider", "metric",
        "radio", "file_uploader", "chat_input", "date_input", "checkbox", "write", "table", "dataframe"
    ]:
        wrap(fn)

    _I18N_PATCHED = True


def apply_ui_theme() -> None:
    st.markdown(
        """
<style>
[data-testid="stAppViewContainer"] {
  background: #f4f7fb;
}
.compass-card {
  background: #ffffff;
  border-radius: 15px;
  box-shadow: 0 8px 28px rgba(15, 35, 95, 0.08);
  padding: 1.1rem 1.2rem;
  margin-bottom: 1rem;
  border: 1px solid #e6ebf5;
}
.ai-zone {
  background: linear-gradient(135deg, #f7f2ff 0%, #eefaf3 100%);
  border-radius: 15px;
  box-shadow: 0 8px 28px rgba(15, 35, 95, 0.08);
  padding: 1.1rem 1.2rem;
  margin-bottom: 1rem;
  border: 1px solid #e6ebf5;
}
.stButton > button {
  background: #002D72;
  color: #ffffff;
  border: 1px solid #002D72;
  border-radius: 10px;
  font-weight: 600;
}
.stButton > button:hover {
  background: #0d3d8f;
  border-color: #0d3d8f;
}
.ai-pulse {
  display: inline-block;
  padding: 0.5rem 0.8rem;
  border-radius: 999px;
  background: #eef2ff;
  border: 1px solid #dce5ff;
  color: #1c3568;
  font-size: 0.92rem;
  animation: compassPulse 1.2s ease-in-out infinite;
}
@keyframes compassPulse {
  0% { transform: scale(1); opacity: 0.8; }
  50% { transform: scale(1.04); opacity: 1; }
  100% { transform: scale(1); opacity: 0.8; }
}
</style>
        """,
        unsafe_allow_html=True,
    )


def card_open(ai_zone: bool = False) -> None:
    css = "ai-zone" if ai_zone else "compass-card"
    st.markdown(f'<div class="{css}">', unsafe_allow_html=True)


def card_close() -> None:
    st.markdown("</div>", unsafe_allow_html=True)


def run_with_ai_pulse(message: str, func: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    pulse = st.empty()
    pulse.markdown(f'<div class="ai-pulse">{message}</div>', unsafe_allow_html=True)
    time.sleep(0.12)
    try:
        return func(*args, **kwargs)
    finally:
        pulse.empty()


def render_intro_page() -> None:
    local_bg = BASE_DIR / "assets" / "independence-hall.png"
    bg_image_url = "https://upload.wikimedia.org/wikipedia/commons/thumb/7/7d/Independence_Hall_in_Philadelphia%2C_Pennsylvania.jpg/1920px-Independence_Hall_in_Philadelphia%2C_Pennsylvania.jpg"
    if local_bg.exists():
        bg_b64 = base64.b64encode(local_bg.read_bytes()).decode("utf-8")
        bg_image_url = f"data:image/png;base64,{bg_b64}"

    intro_css = """
<style>
.compass-hero {
  position: relative;
  min-height: 86vh;
  border-radius: 16px;
  overflow: hidden;
  background-image:
    linear-gradient(rgba(7, 23, 58, 0.56), rgba(7, 23, 58, 0.56)),
    url('__INTRO_BG_URL__');
  background-size: cover;
  background-position: center;
  box-shadow: 0 10px 30px rgba(10, 27, 69, 0.22);
  border: 1px solid rgba(255,255,255,0.2);
}
.compass-hero-content {
  max-width: 980px;
  margin: 0 auto;
  padding: 3.2rem 2.2rem;
  color: #ffffff;
}
.compass-hero-content h1 {
  margin-top: 0;
  font-size: 2.1rem;
  line-height: 1.2;
}
.compass-hero-content h3 {
  margin-top: 0.35rem;
  font-size: 1.2rem;
  font-weight: 500;
  opacity: 0.95;
}
.compass-hero-content p {
  font-size: 1.0rem;
  line-height: 1.7;
}
.compass-hero-content ul {
  line-height: 1.65;
  margin-top: 0.5rem;
}
.compass-hero-content li {
  margin-bottom: 0.45rem;
}
</style>
    """
    st.markdown(intro_css.replace("__INTRO_BG_URL__", bg_image_url), unsafe_allow_html=True)

    st.markdown(
        """
<div class="compass-hero">
  <div class="compass-hero-content">
    <h1>Welcome to COMPASS 2.0: Your Intelligent Resource Navigator</h1>
    <h3>Empowering Pennsylvania Residents through Innovation and Care.</h3>
    <p>
      Navigating public benefits should not be a burden. COMPASS 2.0 is your all-in-one, AI-enhanced portal designed to simplify your journey toward stability and economic growth. Whether you are seeking support for your family or planning your next professional step, our intelligent assistants are here to guide you every step of the way.
    </p>
    <p><strong>How We Can Help You Today:</strong></p>
    <ul>
      <li><strong>Smart Policy Guidance:</strong> Get instant, professional answers to complex benefit rules. Our AI understands the latest 2026 regulations and provides clear, actionable advice tailored to your life changes.</li>
      <li><strong>Stress-Free Documentation:</strong> No more manual data entry. Upload your paystubs or service records, and our multimodal AI will verify them instantly, keeping your "Digital Vault" updated and ready for any application.</li>
      <li><strong>Progress &amp; Growth Tracking:</strong> Stay on top of your monthly goals with our intuitive tracker. We turn compliance into a visual "Resource Ladder," showing you exactly how earned income and community support work together to increase your total household purchasing power.</li>
      <li><strong>Unified Benefit Access:</strong> Apply for Healthcare, Food Support, and Emergency Living Funds in one place, with your information securely shared across programs to save you time and effort.</li>
    </ul>
    <p>
      You are not alone on this journey. We believe in your potential and are committed to providing the tools you need to build a brighter, more secure future for yourself and your loved ones.
    </p>
  </div>
</div>
        """,
        unsafe_allow_html=True,
    )

    b1, b2, b3 = st.columns([2.0, 1.2, 2.0])
    with b2:
        if st.button("Get Started", key="intro_get_started", use_container_width=True):
            st.session_state.intro_seen = True
            st.rerun()


@dataclass
class RuleMatch:
    rule: Dict[str, Any]
    confidence: float
    matched_keywords: List[str]


def load_rules() -> Dict[str, Any]:
    with RULES_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def load_legal_kb() -> List[Dict[str, Any]]:
    if not LEGAL_KB_PATH.exists():
        return []
    with LEGAL_KB_PATH.open("r", encoding="utf-8") as f:
        payload = json.load(f)
    return payload.get("sections", [])


def load_vault() -> Dict[str, Any]:
    if VAULT_PATH.exists():
        with VAULT_PATH.open("r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "profile": {
            "profile_name": "",
            "ssn": "",
            "dob": "",
            "address_proof_type": "",
            "address_proof_note": "",
            "preferred_contact": "",
        },
        "employment": {
            "employer_name": "",
            "employer_ein": "",
        },
        "finances": {
            "monthly_pretax_income": 0.0,
            "last_income_doc_month": "",
        },
        "documents": [],
        "metadata": {
            "last_updated": datetime.utcnow().isoformat(),
        },
    }


def save_vault(vault: Dict[str, Any]) -> None:
    vault.setdefault("metadata", {})["last_updated"] = datetime.utcnow().isoformat()
    with VAULT_PATH.open("w", encoding="utf-8") as f:
        json.dump(vault, f, ensure_ascii=False, indent=2)


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def tokenize(text: str) -> List[str]:
    return re.findall(r"[a-zA-Z0-9\u4e00-\u9fff]+", normalize_text(text))


def build_term_vector(tokens: List[str]) -> Dict[str, float]:
    vec: Dict[str, float] = {}
    if not tokens:
        return vec
    for t in tokens:
        vec[t] = vec.get(t, 0.0) + 1.0
    size = float(len(tokens))
    for k in list(vec.keys()):
        vec[k] = vec[k] / size
    return vec


def cosine_similarity(a: Dict[str, float], b: Dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(v * b.get(k, 0.0) for k, v in a.items())
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def retrieve_legal_context(query: str, legal_kb: List[Dict[str, Any]], top_k: int = 3) -> List[Dict[str, Any]]:
    query_vec = build_term_vector(tokenize(query))
    scored = []
    for section in legal_kb:
        content = f"{section.get('section', '')} {section.get('title', '')} {section.get('text', '')}"
        score = cosine_similarity(query_vec, build_term_vector(tokenize(content)))
        scored.append((score, section))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [s for score, s in scored[:top_k] if score > 0]


def get_openai_api_key() -> str:
    return os.getenv("OPENAI_API_KEY", "").strip()


def parse_json_object(text: str) -> Dict[str, Any]:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    m = re.search(r"\{[\s\S]*\}", text)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}


def extract_duration_hours(text: str) -> float:
    patterns = [
        r"(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|h)\b",
        r"(\d+(?:\.\d+)?)\s*小时",
    ]
    for pat in patterns:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            return float(m.group(1))
    return 0.0


def extract_institution(text: str) -> str:
    patterns = [
        r"(?:at|for|with|in)\s+([A-Za-z0-9&\-\s]{3,60})",
        r"在([\u4e00-\u9fffA-Za-z0-9\-\s]{2,40})(?:做|工作|学习)",
    ]
    for pat in patterns:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            return m.group(1).strip(" .,")
    return "Unknown"


def match_rule(text: str, rules: List[Dict[str, Any]]) -> RuleMatch:
    n_text = normalize_text(text)
    tokens = set(re.findall(r"[a-zA-Z\u4e00-\u9fff]+", n_text))

    best_rule = None
    best_score = 0.0
    best_matched: List[str] = []

    for rule in rules:
        keywords = [k.lower() for k in rule.get("keywords", [])]
        matched = [k for k in keywords if k in n_text or k in tokens]
        if not keywords:
            continue
        score = len(matched) / len(keywords)

        if score > best_score:
            best_score = score
            best_rule = rule
            best_matched = matched

    if best_rule is None:
        fallback_rule = {
            "activity_type": "Unknown Activity",
            "qualifies": False,
            "legal_basis": "55 Pa. Code § 141.86: Activity cannot be counted unless category is verified.",
            "legal_ref": "PA_CODE_55_141_86_UNKNOWN",
        }
        return RuleMatch(rule=fallback_rule, confidence=0.25, matched_keywords=[])

    confidence = min(0.99, 0.55 + (best_score * 0.4))
    if len(best_matched) == 0:
        confidence = 0.3

    return RuleMatch(rule=best_rule, confidence=confidence, matched_keywords=best_matched)


def make_reasoning(activity_type: str, qualifies: bool, matched_keywords: List[str]) -> str:
    keyword_phrase = ", ".join(matched_keywords) if matched_keywords else "no strong policy keyword match"
    if qualifies:
        return (
            f"Activity classified as {activity_type} based on keyword evidence ({keyword_phrase}), "
            "which is listed as qualifying under the policy rule set."
        )
    return (
        f"Activity classified as {activity_type} based on keyword evidence ({keyword_phrase}), "
        "which is non-qualifying or missing mandatory verification under the policy rule set."
    )


def evaluate_activity(text: str, policy: Dict[str, Any]) -> Dict[str, Any]:
    rules = policy.get("activity_rules", [])
    match = match_rule(text, rules)
    duration_hours = extract_duration_hours(text)
    institution = extract_institution(text)

    qualifies = bool(match.rule.get("qualifies", False))
    confidence = round(match.confidence, 3)

    decision = {
        "timestamp": datetime.utcnow().isoformat(),
        "input_text": text,
        "activity_type": match.rule.get("activity_type", "Unknown Activity"),
        "duration_hours": duration_hours,
        "institution": institution,
        "qualifies": qualifies,
        "classification": "Qualifying Community Engagement" if qualifies else "Non-Qualifying",
        "confidence_score": confidence,
        "matched_keywords": match.matched_keywords,
        "legal_basis": match.rule.get("legal_basis") or policy["policy_meta"]["default_legal_basis"],
        "legal_ref": match.rule.get("legal_ref") or policy["policy_meta"]["default_legal_ref"],
        "reasoning": make_reasoning(match.rule.get("activity_type", "Unknown Activity"), qualifies, match.matched_keywords),
        "fallback_action": "FLAG_FOR_HUMAN_REVIEW" if confidence < LOW_CONFIDENCE_THRESHOLD else "AUTO_DECISION",
        "decision_mode": "human_review" if confidence < LOW_CONFIDENCE_THRESHOLD else "auto",
    }

    if decision["fallback_action"] == "FLAG_FOR_HUMAN_REVIEW":
        decision["reasoning"] += (
            f" Confidence {confidence} is below threshold {LOW_CONFIDENCE_THRESHOLD}; "
            "activity is sent to Human-in-the-loop review."
        )

    return decision


def evaluate_activity_with_ai(text: str, policy: Dict[str, Any], legal_kb: List[Dict[str, Any]]) -> Dict[str, Any]:
    baseline = evaluate_activity(text, policy)
    legal_hits = retrieve_legal_context(text, legal_kb, top_k=3)
    api_key = get_openai_api_key()
    if not api_key:
        baseline["reasoning"] += " OpenAI API key missing; using local rule engine."
        return baseline

    legal_context = "\n".join(
        f"- {item.get('section', '')}: {item.get('title', '')} | {item.get('text', '')}"
        for item in legal_hits
    )
    if not legal_context:
        legal_context = f"- {policy['policy_meta']['default_legal_ref']}: {policy['policy_meta']['default_legal_basis']}"

    prompt = f"""
You are a Pennsylvania public-benefits caseworker assistant.
Use the policy context (RAG) and evaluate this user activity.

User activity: {text}
Policy context:
{legal_context}

Return ONLY JSON with keys:
activity_type, qualifies, confidence_score, duration_hours, institution, reasoning, legal_basis, legal_ref, warm_message
Rules:
- If confidence_score < {LOW_CONFIDENCE_THRESHOLD}, set reasoning to include need for human review.
- Always include legal_basis and legal_ref.
- Keep confidence_score between 0 and 1.
""".strip()

    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        response = client.responses.create(
            model="gpt-4.1-mini",
            input=[
                {"role": "system", "content": [{"type": "input_text", "text": COMPASS_SYSTEM_MESSAGE}]},
                {"role": "user", "content": [{"type": "input_text", "text": prompt}]},
            ],
            temperature=0.1,
        )
        raw = response.output_text
        payload = parse_json_object(raw)
        if not payload:
            baseline["reasoning"] += " LLM output not parseable; using local rule engine."
            return baseline
        decision = {
            **baseline,
            "activity_type": payload.get("activity_type", baseline["activity_type"]),
            "qualifies": bool(payload.get("qualifies", baseline["qualifies"])),
            "classification": (
                "Qualifying Community Engagement"
                if bool(payload.get("qualifies", baseline["qualifies"]))
                else "Non-Qualifying"
            ),
            "confidence_score": round(float(payload.get("confidence_score", baseline["confidence_score"])), 3),
            "duration_hours": float(payload.get("duration_hours", baseline["duration_hours"])),
            "institution": payload.get("institution", baseline["institution"]),
            "reasoning": payload.get("reasoning", baseline["reasoning"]),
            "legal_basis": payload.get("legal_basis", baseline["legal_basis"]),
            "legal_ref": payload.get("legal_ref", baseline["legal_ref"]),
            "warm_message": payload.get("warm_message", ""),
            "rag_context": legal_hits,
        }
        decision["fallback_action"] = (
            "FLAG_FOR_HUMAN_REVIEW"
            if decision["confidence_score"] < LOW_CONFIDENCE_THRESHOLD
            else "AUTO_DECISION"
        )
        decision["decision_mode"] = "human_review" if decision["fallback_action"] == "FLAG_FOR_HUMAN_REVIEW" else "auto"
        return decision
    except Exception as exc:
        baseline["reasoning"] += f" LLM call failed ({exc.__class__.__name__}); using local rule engine."
        baseline["rag_context"] = legal_hits
        return baseline


def parse_date(value: str) -> Optional[date]:
    if not value:
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def parse_document_fields(raw_text: str, filename: str, policy: Dict[str, Any]) -> Dict[str, Any]:
    text = f"{filename}\n{raw_text}"
    profile_name = ""
    employer_ein = ""
    total_hours = 0.0
    issue_date = ""

    name_match = re.search(r"(?:name|employee)\s*[:\-]\s*([A-Za-z\s]{2,60})", text, flags=re.IGNORECASE)
    ein_match = re.search(r"(?:ein|tax\s*id)\s*[:\-]\s*([0-9]{2}-?[0-9]{7})", text, flags=re.IGNORECASE)
    hours_match = re.search(r"(?:total\s*hours|hours)\s*[:\-]\s*(\d+(?:\.\d+)?)", text, flags=re.IGNORECASE)
    date_match = re.search(r"(?:date|issued?)\s*[:\-]\s*([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{2}/[0-9]{2}/[0-9]{4})", text, flags=re.IGNORECASE)

    if name_match:
        profile_name = name_match.group(1).strip()
    if ein_match:
        raw_ein = ein_match.group(1).replace("-", "")
        employer_ein = f"{raw_ein[:2]}-{raw_ein[2:]}" if len(raw_ein) == 9 else ein_match.group(1)
    if hours_match:
        total_hours = float(hours_match.group(1))
    if date_match:
        issue_date = date_match.group(1)

    required = policy["document_rules"]["required_fields"]
    found = {
        "profile_name": bool(profile_name),
        "employer_ein": bool(employer_ein),
        "total_hours": total_hours > 0,
        "issue_date": bool(issue_date),
    }

    completeness = sum(1 for k in required if found.get(k, False)) / len(required)
    base_conf = 0.45 + 0.5 * completeness
    confidence = round(min(0.99, base_conf), 3)
    is_sufficient = completeness == 1.0 and confidence >= LOW_CONFIDENCE_THRESHOLD

    decision = {
        "timestamp": datetime.utcnow().isoformat(),
        "filename": filename,
        "extracted_fields": {
            "profile_name": profile_name,
            "employer_ein": employer_ein,
            "total_hours": total_hours,
            "issue_date": issue_date,
        },
        "profile_name_match": None,
        "confidence_score": confidence,
        "supports_monthly_compliance": bool(is_sufficient and total_hours > 0),
        "legal_basis": policy["document_rules"]["legal_basis"],
        "legal_ref": policy["document_rules"]["legal_ref"],
        "reasoning": (
            "Document OCR prototype extracted required verification fields and evaluated completeness "
            f"{completeness:.0%} against policy requirements."
        ),
        "fallback_action": "FLAG_FOR_HUMAN_REVIEW" if confidence < LOW_CONFIDENCE_THRESHOLD else "AUTO_DECISION",
    }

    if confidence < LOW_CONFIDENCE_THRESHOLD:
        decision["reasoning"] += " Low extraction confidence triggers manual caseworker review."

    return decision


def analyze_document_with_ai(
    uploaded_file: Any,
    raw_text: str,
    policy: Dict[str, Any],
    legal_kb: List[Dict[str, Any]],
    vault: Dict[str, Any],
    required_hours: float,
) -> Dict[str, Any]:
    fallback = parse_document_fields(raw_text, uploaded_file.name, policy)
    query = f"{uploaded_file.name}\n{raw_text}\nproof of hours for monthly 80-hour requirement"
    legal_hits = retrieve_legal_context(query, legal_kb, top_k=3)
    fallback["rag_context"] = legal_hits

    api_key = get_openai_api_key()
    if not api_key:
        fallback["reasoning"] += " OpenAI API key missing; using regex extraction fallback."
        return fallback

    mime = uploaded_file.type or ""
    uploaded_file.seek(0)
    file_bytes = uploaded_file.read()
    uploaded_file.seek(0)
    profile_name = vault.get("profile", {}).get("profile_name", "")
    hour_logs = st.session_state.get("hour_logs", [])
    confirmed_hours, provisional_hours = calc_hours_from_logs(hour_logs)
    current_hours = confirmed_hours + provisional_hours

    legal_context = "\n".join(
        f"- {item.get('section', '')}: {item.get('title', '')} | {item.get('text', '')}"
        for item in legal_hits
    )
    if not legal_context:
        legal_context = f"- {policy['document_rules']['legal_ref']}: {policy['document_rules']['legal_basis']}"

    prompt = f"""
You are reviewing a benefits proof document like a human case worker.
Questions you MUST answer:
1) Does the document name match profile_name: "{profile_name}"?
2) Does it prove monthly qualifying hours for an {required_hours}-hour requirement?
3) Is image/document quality sufficient for manual audit?

Policy context:
{legal_context}

Extra OCR text:
{raw_text}

Current known hours this month: {current_hours}

Return ONLY JSON with keys:
doc_type, month_label, extracted_fields, profile_name_match, confidence_score,
supports_monthly_compliance, hours_gap, quality_warning, recommendation,
legal_basis, legal_ref, reasoning, warm_message
Where extracted_fields has profile_name, employer_ein, total_hours, issue_date.
Always include legal_basis and legal_ref.
If confidence_score < {LOW_CONFIDENCE_THRESHOLD}, recommendation must include FLAG_FOR_HUMAN_REVIEW.
""".strip()

    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        content_items: List[Dict[str, Any]] = [{"type": "input_text", "text": prompt}]
        if mime.startswith("image/") and file_bytes:
            b64 = base64.b64encode(file_bytes).decode("utf-8")
            content_items.append(
                {
                    "type": "input_image",
                    "image_url": f"data:{mime};base64,{b64}",
                }
            )
        response = client.responses.create(
            model="gpt-4.1-mini",
            input=[
                {"role": "system", "content": [{"type": "input_text", "text": COMPASS_SYSTEM_MESSAGE}]},
                {"role": "user", "content": content_items},
            ],
            temperature=0.1,
        )
        payload = parse_json_object(response.output_text)
        if not payload:
            fallback["reasoning"] += " LLM output not parseable; using regex extraction fallback."
            return fallback

        extracted = payload.get("extracted_fields", {}) or {}
        hours_from_doc = float(extracted.get("total_hours", fallback["extracted_fields"].get("total_hours", 0.0)) or 0.0)
        hours_gap = max(0.0, required_hours - (current_hours + hours_from_doc))
        confidence = round(float(payload.get("confidence_score", fallback["confidence_score"])), 3)
        decision = {
            "timestamp": datetime.utcnow().isoformat(),
            "filename": uploaded_file.name,
            "doc_type": payload.get("doc_type", "Supporting Document"),
            "month_label": payload.get("month_label", datetime.now().strftime("%Y-%m")),
            "extracted_fields": {
                "profile_name": extracted.get("profile_name", fallback["extracted_fields"].get("profile_name", "")),
                "employer_ein": extracted.get("employer_ein", fallback["extracted_fields"].get("employer_ein", "")),
                "total_hours": hours_from_doc,
                "issue_date": extracted.get("issue_date", fallback["extracted_fields"].get("issue_date", "")),
            },
            "profile_name_match": payload.get("profile_name_match", fallback.get("profile_name_match")),
            "confidence_score": confidence,
            "supports_monthly_compliance": bool(payload.get("supports_monthly_compliance", False)),
            "hours_gap": round(hours_gap, 2),
            "quality_warning": payload.get("quality_warning", ""),
            "recommendation": payload.get("recommendation", ""),
            "reasoning": payload.get("reasoning", fallback["reasoning"]),
            "warm_message": payload.get("warm_message", ""),
            "legal_basis": payload.get("legal_basis", policy["document_rules"]["legal_basis"]),
            "legal_ref": payload.get("legal_ref", policy["document_rules"]["legal_ref"]),
            "rag_context": legal_hits,
        }
        decision["fallback_action"] = (
            "FLAG_FOR_HUMAN_REVIEW" if confidence < LOW_CONFIDENCE_THRESHOLD else "AUTO_DECISION"
        )
        if decision["fallback_action"] == "FLAG_FOR_HUMAN_REVIEW" and "FLAG_FOR_HUMAN_REVIEW" not in decision["recommendation"]:
            decision["recommendation"] = f"{decision.get('recommendation', '').strip()} FLAG_FOR_HUMAN_REVIEW".strip()
        return decision
    except Exception as exc:
        fallback["reasoning"] += f" LLM call failed ({exc.__class__.__name__}); using regex extraction fallback."
        return fallback


def analyze_document_conversational(
    file_name: str,
    mime: str,
    file_bytes: bytes,
    policy: Dict[str, Any],
    legal_kb: List[Dict[str, Any]],
    vault: Dict[str, Any],
) -> Dict[str, Any]:
    raw_text = ""
    fallback = parse_document_fields(raw_text, file_name, policy)
    query = f"{file_name}\n{raw_text}\nincome, volunteer proof, lease, benefits documents"
    legal_hits = retrieve_legal_context(query, legal_kb, top_k=2)
    default_basis = policy["document_rules"]["legal_basis"]
    default_ref = policy["document_rules"]["legal_ref"]
    legal_basis = legal_hits[0].get("text", default_basis) if legal_hits else default_basis
    legal_ref = legal_hits[0].get("section", default_ref) if legal_hits else default_ref

    api_key = get_openai_api_key()
    if not api_key:
        extracted = fallback.get("extracted_fields", {})
        income_hint = "This appears to be income-related material."
        if extracted.get("total_hours", 0) > 0:
            income_hint = "I detected work-hour related information."
        return {
            "filename": file_name,
            "doc_type": "Unknown",
            "summary": f"I reviewed this file. {income_hint}",
            "question_to_user": "Would you like me to update this information in 'My Personal Info', or keep it unchanged for now?",
            "suggested_action": "update_vault",
            "compliance_status": "needs_review",
            "reusable_for": [],
            "non_compliance_reasons": ["I could not complete a reliable compliance check without AI service."],
            "missing_items": ["Please provide a clearer file or additional supporting documents."],
            "confidence_score": 0.7,
            "legal_basis": legal_basis,
            "legal_ref": legal_ref,
            "fallback_action": "FLAG_FOR_HUMAN_REVIEW",
            "extracted": {
                "profile_name": extracted.get("profile_name", ""),
                "institution": extracted.get("employer_ein", ""),
                "hours": float(extracted.get("total_hours", 0.0) or 0.0),
                "pretax_income": 0.0,
                "month_label": datetime.now().strftime("%Y-%m"),
            },
        }

    b64 = base64.b64encode(file_bytes).decode("utf-8")
    profile_name = vault.get("profile", {}).get("profile_name", "")
    prompt = f"""
You are a friendly Pennsylvania social-benefits assistant.
First describe the key information you read from the document, then ask a follow-up question based on document type.
Style requirements:
- Use first-person voice, for example: "I can see..."
- Return JSON only.

Intent rules:
- If hours-related (volunteer/work-hour proof), set question_to_user like:
  "I can clearly read your volunteer proof. Do you want me to add these X hours to your progress tracker now?"
  and set suggested_action to add_hours.
- If income-related (paystub/income proof), set question_to_user like:
  "This looks like a new paystub. Would you like me to update your latest monthly income in 'My Personal Info' for future auto-fill?"
  and set suggested_action to update_vault.
- Otherwise set suggested_action to ask_more.
- Assess document completeness/compliance:
  - compliant: document is usable as-is for at least one proof category.
  - non_compliant: document has specific deficiencies.
  - needs_review: uncertain, low-quality, or ambiguous evidence.
- If compliant, provide reusable_for as an array chosen from:
  ["Identity Verification", "Income Proof", "Work-Hour Proof", "Address Proof", "Asset Proof", "Training/Program Proof"].
- If non_compliant or needs_review, provide:
  non_compliance_reasons (array of specific issues) and missing_items (array of what is still needed).

OCR context:
{raw_text}
Known name for optional matching: {profile_name}

Return JSON fields:
doc_type, summary, question_to_user, suggested_action, confidence_score, legal_basis, legal_ref,
compliance_status, reusable_for, non_compliance_reasons, missing_items,
extracted(profile_name, institution, hours, pretax_income, month_label)
Use this legal priority:
legal_ref: {legal_ref}
legal_basis: {legal_basis}
""".strip()

    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        response = client.responses.create(
            model="gpt-4.1-mini",
            input=[
                {"role": "system", "content": [{"type": "input_text", "text": COMPASS_SYSTEM_MESSAGE}]},
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": prompt},
                        {"type": "input_image", "image_url": f"data:{mime};base64,{b64}"},
                    ],
                }
            ],
            temperature=0.2,
        )
        payload = parse_json_object(response.output_text)
        if not payload:
            raise ValueError("OpenAI output not parseable")
        extracted = payload.get("extracted", {}) or {}
        confidence = round(float(payload.get("confidence_score", 0.8)), 3)
        result = {
            "filename": file_name,
            "doc_type": payload.get("doc_type", "Unknown"),
            "summary": payload.get("summary", "I reviewed the file and extracted the key information."),
            "question_to_user": payload.get("question_to_user", "Would you like me to update this information in the related module?"),
            "suggested_action": payload.get("suggested_action", "ask_more"),
            "compliance_status": payload.get("compliance_status", "needs_review"),
            "reusable_for": payload.get("reusable_for", []) or [],
            "non_compliance_reasons": payload.get("non_compliance_reasons", []) or [],
            "missing_items": payload.get("missing_items", []) or [],
            "confidence_score": confidence,
            "legal_basis": payload.get("legal_basis", legal_basis),
            "legal_ref": payload.get("legal_ref", legal_ref),
            "fallback_action": "FLAG_FOR_HUMAN_REVIEW" if confidence < LOW_CONFIDENCE_THRESHOLD else "AUTO_DECISION",
            "extracted": {
                "profile_name": extracted.get("profile_name", ""),
                "institution": extracted.get("institution", ""),
                "hours": float(extracted.get("hours", 0.0) or 0.0),
                "pretax_income": float(extracted.get("pretax_income", 0.0) or 0.0),
                "month_label": extracted.get("month_label", datetime.now().strftime("%Y-%m")),
            },
        }
        return result
    except Exception:
        extracted = fallback.get("extracted_fields", {})
        return {
            "filename": file_name,
            "doc_type": "Unknown",
            "summary": "I reviewed this file, but a few fields still need your confirmation.",
            "question_to_user": "Do you want me to save the recognized information to 'My Personal Info' first?",
            "suggested_action": "update_vault",
            "compliance_status": "needs_review",
            "reusable_for": [],
            "non_compliance_reasons": ["I could not fully verify this document from the current upload."],
            "missing_items": ["Please upload a clearer copy with complete key fields."],
            "confidence_score": 0.68,
            "legal_basis": legal_basis,
            "legal_ref": legal_ref,
            "fallback_action": "FLAG_FOR_HUMAN_REVIEW",
            "extracted": {
                "profile_name": extracted.get("profile_name", ""),
                "institution": extracted.get("employer_ein", ""),
                "hours": float(extracted.get("total_hours", 0.0) or 0.0),
                "pretax_income": 0.0,
                "month_label": datetime.now().strftime("%Y-%m"),
            },
        }


def register_materials_to_personal_pool(uploaded_files: List[Any]) -> int:
    if not uploaded_files:
        return 0
    pool = st.session_state.get("quick_review_materials", [])
    existing_hashes = {m.get("file_hash", "") for m in pool}
    added = 0
    for f in uploaded_files:
        file_bytes = f.getvalue()
        file_hash = hashlib.sha256(file_bytes).hexdigest()
        if file_hash in existing_hashes:
            continue
        pool.append(
            {
                "id": str(uuid4()),
                "filename": f.name,
                "mime_type": f.type or "application/octet-stream",
                "size": len(file_bytes),
                "file_hash": file_hash,
                "bytes_b64": base64.b64encode(file_bytes).decode("utf-8"),
            }
        )
        existing_hashes.add(file_hash)
        added += 1
    st.session_state.quick_review_materials = pool
    return added


def personal_material_labels(vault: Dict[str, Any]) -> List[str]:
    labels: List[str] = []
    for m in st.session_state.get("quick_review_materials", []):
        labels.append(f"个人材料池 | {m.get('filename', 'unknown')}")
    for d in vault.get("documents", []):
        labels.append(f"个人材料箱 | {d.get('filename', 'unknown')}")
    return labels


def apply_document_to_vault(vault: Dict[str, Any], doc_decision: Dict[str, Any]) -> Dict[str, Any]:
    fields = doc_decision.get("extracted_fields", {})

    if fields.get("profile_name"):
        vault["profile"]["profile_name"] = fields["profile_name"]
    if fields.get("employer_ein"):
        vault["employment"]["employer_ein"] = fields["employer_ein"]

    issue_date = parse_date(fields.get("issue_date", ""))
    expiration_date = ""
    if issue_date:
        expiration_date = (issue_date + timedelta(days=365)).isoformat()

    vault.setdefault("documents", []).append(
        {
            "filename": doc_decision.get("filename", "unknown"),
            "parsed_at": datetime.utcnow().isoformat(),
            "issue_date": fields.get("issue_date", ""),
            "expiration_date": expiration_date,
            "confidence_score": doc_decision.get("confidence_score", 0.0),
            "supports_monthly_compliance": doc_decision.get("supports_monthly_compliance", False),
            "legal_basis": doc_decision.get("legal_basis", ""),
            "legal_ref": doc_decision.get("legal_ref", ""),
        }
    )
    return vault


def compliance_status(confirmed: float, provisional: float, required: float) -> Tuple[str, str]:
    if confirmed >= required:
        return "Green", "Compliant"
    if (confirmed + provisional) >= required or confirmed >= (0.75 * required):
        return "Yellow", "Risk"
    return "Red", "Non-Compliant"


def household_fpl_monthly(household_size: int) -> float:
    annual = FPL_ANNUAL_BASE + max(0, household_size - 1) * FPL_ANNUAL_ADDL
    return annual / 12.0


def estimate_snap_amount(income: float, base_income: float, base_snap: float, snap_limit: float) -> float:
    if income >= snap_limit:
        return 0.0
    return max(0.0, base_snap - SNAP_REDUCTION_SLOPE * max(0.0, income - base_income))


def medicaid_status_for_income(income: float, medicaid_limit: float) -> str:
    if income <= medicaid_limit:
        return "稳定保障期"
    if income <= medicaid_limit + 250:
        return "过渡衔接期"
    return "市场补贴衔接期"


def healthcare_support_value(status: str) -> float:
    if status == "稳定保障期":
        return 520.0
    if status == "过渡衔接期":
        return 330.0
    return 260.0


def healthcare_support_label(status: str) -> str:
    if status == "稳定保障期":
        return "医保支持"
    if status == "过渡衔接期":
        return "医保过渡支持"
    return "Pennie 医保补贴"


def build_benefit_projection_rows(current_income: float, household_size: int) -> Dict[str, Any]:
    fpl_m = household_fpl_monthly(household_size)
    medicaid_limit = MEDICAID_LIMIT_MULTIPLIER * fpl_m
    snap_limit = SNAP_LIMIT_MULTIPLIER * fpl_m
    base_income = max(0.0, current_income - 600.0)
    base_snap = 520.0
    base_expense = 1500.0 + 220.0 * max(0, household_size - 1)

    rows: List[Dict[str, Any]] = []
    start = max(0, int(current_income) - 1000)
    end = int(current_income) + 1000
    grid = list(range((start // 200) * 200, ((end // 200) + 1) * 200 + 1, 200))
    if int(current_income) not in grid:
        grid.append(int(current_income))
        grid.sort()

    current_net = None
    for income in grid:
        snap_amt = estimate_snap_amount(float(income), base_income, base_snap, snap_limit)
        support_status = medicaid_status_for_income(float(income), medicaid_limit)
        support_val = healthcare_support_value(support_status)
        support_label = healthcare_support_label(support_status)
        tax = 0.12 * float(income)
        take_home = float(income) - tax
        net_income = (take_home + snap_amt + support_val) - base_expense

        if income == int(current_income):
            current_net = net_income

        rows.append(
            {
                "income": float(income),
                "wage": round(take_home, 2),
                "snap": round(snap_amt, 2),
                "healthcare_support": round(support_val, 2),
                "healthcare_label": support_label,
                "support_status": support_status,
                "total_purchasing_power": round(net_income, 2),
            }
        )

    if current_net is None:
        current_net = rows[len(rows) // 2]["total_purchasing_power"]

    for r in rows:
        r["net_gain_loss"] = round(r["total_purchasing_power"] - current_net, 2)

    current_row = min(rows, key=lambda r: abs(r["income"] - current_income))
    return {
        "rows": rows,
        "current_row": current_row,
        "medicaid_limit": round(medicaid_limit, 2),
        "snap_limit": round(snap_limit, 2),
        "fpl_monthly": round(fpl_m, 2),
    }


def render_total_resource_navigator() -> None:
    st.markdown("**我的全额资源导航 (My Total Resource Navigator)**")
    st.caption("Understand every bit of support you have, and plan a better tomorrow.")

    st.session_state.current_income = st.slider(
        "预测月收入 ($)",
        min_value=0,
        max_value=6000,
        step=50,
        value=int(st.session_state.current_income),
        key="current_income_slider",
    )
    st.session_state.current_income = float(st.session_state.current_income_slider)
    st.session_state.household_size_for_cliff = st.number_input(
        "家庭人数",
        min_value=1,
        max_value=12,
        value=int(st.session_state.household_size_for_cliff),
        step=1,
        key="household_size_cliff_input",
    )
    st.session_state.household_size_for_cliff = int(st.session_state.household_size_cliff_input)

    projection = build_benefit_projection_rows(
        current_income=st.session_state.current_income,
        household_size=st.session_state.household_size_for_cliff,
    )
    rows = projection["rows"]
    current = projection["current_row"]
    current_net = float(current["total_purchasing_power"])
    prev_income = max(0.0, st.session_state.current_income - 200.0)
    prev_row = min(rows, key=lambda r: abs(r["income"] - prev_income))
    improved = current_net >= float(prev_row["total_purchasing_power"])
    delta_now = current_net - float(prev_row["total_purchasing_power"])
    st.session_state.latest_resource_snapshot = {
        "income": float(st.session_state.current_income),
        "household_size": int(st.session_state.household_size_for_cliff),
        "wage_take_home": float(current["wage"]),
        "snap_support": float(current["snap"]),
        "healthcare_support": float(current["healthcare_support"]),
        "healthcare_label": current["healthcare_label"],
        "total_purchasing_power": float(current["total_purchasing_power"]),
    }

    st.markdown("### 板块 A：资源增长滑动条 (Your Path to Growth)")
    total_support = float(current["snap"]) + float(current["healthcare_support"])
    take_home = float(current["wage"])
    base_expense = (take_home + total_support) - current_net
    ratio = min(1.0, st.session_state.current_income / 6000.0)
    start_rgb = (214, 236, 255)
    end_rgb = (182, 247, 195)
    bg = tuple(int(start_rgb[i] + (end_rgb[i] - start_rgb[i]) * ratio) for i in range(3))
    bg_color = f"rgb({bg[0]}, {bg[1]}, {bg[2]})"
    status_line = (
        f"当您赚到 ${st.session_state.current_income:,.0f} 时，部分支持会进入衔接阶段，"
        f"但您的家庭总资源相比上一个收入台阶 {'增加' if delta_now >= 0 else '变化'}了 ${abs(delta_now):,.0f}。我们将协助您平稳切换。"
    )
    st.markdown(
        f"""
<div style="background:{bg_color};padding:16px 18px;border-radius:12px;">
  <div style="font-size:20px;font-weight:700;">总购买力：${current_net:,.2f}</div>
  <div style="margin-top:8px;">{status_line}</div>
</div>
""",
        unsafe_allow_html=True,
    )

    st.markdown("### 板块 B：财务总览卡片 (Your Monthly Pocket Summary)")
    st.info(
        f"本月您可以使用的总资源 = 您的汗水 (工资 ${take_home:,.2f}) + 社区的支持 (🍞 SNAP ${float(current['snap']):,.2f} + "
        f"🩺 {current['healthcare_label']} ${float(current['healthcare_support']):,.2f}) - 基本生活账单 (${base_expense:,.2f})"
    )
    if improved:
        st.success("这个收入档位下，您的总购买力在继续上升。")
    else:
        st.warning("这个收入档位下，增幅放缓。建议结合补贴切换方案一起规划。")

    st.markdown("### 板块 C：资源阶梯图 (The Resource Ladder)")
    chart_df = pd.DataFrame(rows)[["income", "wage", "snap", "healthcare_support"]].copy()
    chart_df = chart_df.rename(
        columns={"income": "收入", "wage": "工资", "snap": "SNAP", "healthcare_support": "医保/补贴支持"}
    ).set_index("收入")
    st.bar_chart(chart_df, stack=True)
    best_row = max(rows, key=lambda r: r["total_purchasing_power"])
    st.caption(f"Best target zone: around income ${best_row['income']:.0f}, your net gain is highest.")
    st.info(
        f"AI 鼓励语：当您赚到 ${st.session_state.current_income:,.0f} 时，"
        f"系统已自动把支持路径从“医保支持”平滑过渡到“{current['healthcare_label']}”，"
        "帮助您在收入提升时保持保障连续。"
    )

    st.markdown("### 支持明细参考")
    impact_rows = []
    for r in rows:
        impact_rows.append(
            {
                "收入阶梯": int(r["income"]),
                "🍞 SNAP 支持": f"${float(r['snap']):,.2f}",
                "🩺 医保/补贴状态": r["support_status"],
                "净增益/损 (Net Gain/Loss)": f"${float(r['net_gain_loss']):,.2f}",
            }
        )
    st.table(impact_rows)

    st.markdown("### AI 过渡支持建议")
    if current["support_status"] != "稳定保障期":
        st.info("您可以考虑使用 Pennie（宾州官方医保市场）的保费税收抵免，平稳接续当前保障。")
    else:
        st.info("当前支持状态稳定，建议按月更新收入，提前规划下一步提升。")
    st.markdown(
        "- [点击此处了解如何向县援助办公室 (CAO) 报告收入变更](https://www.dhs.pa.gov/Services/Assistance/Pages/default.aspx)\n"
        "- [查看 Pennie 官方医保市场](https://pennie.com/)"
    )

    st.caption("Simulation results are based on a 2026 Pennsylvania policy prototype and are not final administrative determinations.")


def render_personal_info_page(vault: Dict[str, Any], required_hours: float) -> None:
    st.subheader("My Personal Information")
    st.caption("This page centralizes your profile, monthly hours, income/support snapshot, and personal documents.")
    card_open()

    st.markdown("### 基础资料")
    name = st.text_input("Name", value=vault.get("profile", {}).get("profile_name", ""), key="pi_name")
    ssn = st.text_input("SSN", value=vault.get("profile", {}).get("ssn", ""), key="pi_ssn", placeholder="123-45-6789")
    dob = st.text_input("Date of Birth (YYYY-MM-DD)", value=vault.get("profile", {}).get("dob", ""), key="pi_dob")
    proof_options = ["", "Lease", "Utility Bill", "ID Card", "Shelter Letter", "Other"]
    current_proof = vault.get("profile", {}).get("address_proof_type", "")
    proof_index = proof_options.index(current_proof) if current_proof in proof_options else 0
    address_proof_type = st.selectbox(
        "Proof of Address Type",
        proof_options,
        index=proof_index,
        key="pi_address_proof_type",
    )
    address_proof_note = st.text_input(
        "Address Proof ID/Notes",
        value=vault.get("profile", {}).get("address_proof_note", ""),
        key="pi_address_proof_note",
    )
    contact = st.text_input("Contact Information", value=vault.get("profile", {}).get("preferred_contact", ""), key="pi_contact")
    employer_ein = st.text_input("Employer EIN", value=vault.get("employment", {}).get("employer_ein", ""), key="pi_ein")
    monthly_income = st.number_input(
        "Pretax Monthly Income ($)",
        min_value=0.0,
        max_value=100000.0,
        value=float(vault.get("finances", {}).get("monthly_pretax_income", 0.0) or 0.0),
        step=50.0,
        key="pi_monthly_income",
    )
    bank_savings = st.number_input(
        "Bank Savings ($)",
        min_value=0.0,
        max_value=500000.0,
        value=float(vault.get("finances", {}).get("bank_savings", 0.0) or 0.0),
        step=100.0,
        key="pi_bank_savings",
    )
    if st.button("保存个人信息", key="pi_save_profile"):
        vault["profile"]["profile_name"] = name
        vault["profile"]["ssn"] = ssn
        vault["profile"]["dob"] = dob
        vault["profile"]["address_proof_type"] = st.session_state.get("pi_address_proof_type", "")
        vault["profile"]["address_proof_note"] = address_proof_note
        vault["profile"]["preferred_contact"] = contact
        vault["employment"]["employer_ein"] = employer_ein
        vault.setdefault("finances", {})
        vault["finances"]["monthly_pretax_income"] = float(monthly_income)
        vault["finances"]["bank_savings"] = float(bank_savings)
        save_vault(vault)
        st.success("已保存到个人信息。")
    card_close()

def render_activity_feedback(decision: Dict[str, Any]) -> None:
    st.success("AI 助手已完成初步政策导读。")
    activity = decision.get("activity_type", "未知活动")
    duration = float(decision.get("duration_hours", 0.0))
    qualifies = bool(decision.get("qualifies", False))
    confidence = float(decision.get("confidence_score", 0.0))
    label = "可计入社区参与时数" if qualifies else "暂不计入社区参与时数"
    st.write(f"识别结果：您描述的活动被识别为“{activity}”，时长约 {duration} 小时。")
    st.write(f"合规性：{label}。")
    if confidence < LOW_CONFIDENCE_THRESHOLD:
        st.warning("温馨提示：当前判断把握度偏低，已自动转给人工专员复核，避免误判影响您的权益。")
    else:
        st.info("温馨提示：目前材料逻辑清晰，系统已完成自动初审。")
    st.caption(f"法律依据：{decision.get('legal_basis', '')}（{decision.get('legal_ref', '')}）")
    with st.expander("查看技术详情（可选）"):
        st.json(decision)


def render_document_feedback(decision: Dict[str, Any], required_hours: float) -> None:
    st.success("AI 助手已为您完成初步审核！ ✨")
    month_label = decision.get("month_label", datetime.now().strftime("%Y-%m"))
    doc_type = decision.get("doc_type", "证明材料")
    extracted = decision.get("extracted_fields", {})
    doc_hours = float(extracted.get("total_hours", 0.0) or 0.0)
    gap = float(decision.get("hours_gap", max(0.0, required_hours - doc_hours)))
    st.write(f"识别结果：这是一份 {month_label} 的{doc_type}。")
    st.write(f"合规性：识别到工时 {doc_hours} 小时，距离本月 {required_hours:.0f} 小时目标还需补充 {gap:.1f} 小时。")

    quality_warning = decision.get("quality_warning", "")
    if quality_warning:
        st.warning(f"温馨提示：{quality_warning}")
    elif decision.get("fallback_action") == "FLAG_FOR_HUMAN_REVIEW":
        st.warning("温馨提示：材料存在不确定项，已自动转入人工复核，以保护您的权益。")
    else:
        st.info("温馨提示：当前材料通过系统初审，可继续补充本月活动证明以完成达标。")

    st.caption(f"法律依据：{decision.get('legal_basis', '')}（{decision.get('legal_ref', '')}）")
    c1, c2, c3 = st.columns(3)
    with c1:
        if st.button("重新拍照", key="doc_retake"):
            st.info("请上传更清晰的图片，确保姓名、日期、工时和机构信息完整可见。")
    with c2:
        if st.button("查看本月还差多少", key="doc_gap"):
            st.info(f"当前估算仍需补充 {gap:.1f} 小时合规活动证明。")
    with c3:
        if st.button("联系我的专员", key="doc_contact"):
            st.info("已记录“联系专员”意向，请在业务板块补充联系偏好。")

    with st.expander("查看技术详情（可选）"):
        st.json(decision)


def generate_policy_guidance(question: str, policy: Dict[str, Any], legal_kb: List[Dict[str, Any]]) -> Dict[str, Any]:
    legal_hits = retrieve_legal_context(question, legal_kb, top_k=3)
    default_basis = policy["policy_meta"]["default_legal_basis"]
    default_ref = policy["policy_meta"]["default_legal_ref"]
    api_key = get_openai_api_key()

    def fallback_payload() -> Dict[str, Any]:
        top = legal_hits[0] if legal_hits else {}
        return {
            "deep_interpretation": (
                "Based on the current policy context, this life change can affect eligibility and reporting duties across multiple benefit programs. "
                "In Pennsylvania 2026 operations, unemployment or income shifts should be reviewed for both Health Coverage (Medicaid) and Family Food Support (SNAP). "
                "For related consultations, case planning should include the monthly 80-hour community engagement requirement where applicable."
            ),
            "action_guide": [
                "Update identity and household profile details first.",
                "Prepare recent income, job status, and activity documentation.",
                "Review potential impacts on both Medicaid and SNAP together.",
                "Confirm whether 80-hour engagement documentation is needed for your case.",
            ],
            "legal_basis_items": [top.get("text", default_basis)],
            "legal_ref": top.get("section", default_ref),
            "guided_question": "Would you like me to walk you through starting a benefits application now?",
            "confidence_score": 0.75,
            "fallback_action": "FLAG_FOR_HUMAN_REVIEW",
        }

    if not api_key:
        return fallback_payload()

    legal_context = "\n".join(
        f"- {item.get('section', '')}: {item.get('title', '')} | {item.get('text', '')}"
        for item in legal_hits
    )
    if not legal_context:
        legal_context = f"- {default_ref}: {default_basis}"

    prompt = f"""
You are a Pennsylvania benefits policy assistant. Answer in plain, friendly English and avoid jargon.
User question: {question}

Policy context (RAG):
{legal_context}

Return JSON only with keys:
deep_interpretation, action_guide, legal_basis_items, legal_ref, guided_question, confidence_score, fallback_action
Rules:
- deep_interpretation: 2-3 short paragraphs with policy logic and cross-program impacts
- action_guide: array of 3-5 concrete steps
- legal_basis_items: array of legal basis lines with PA Code context
- guided_question: one next-step question that moves the user forward
- include legal_ref
- for unemployment / Medicaid / SNAP related consultations, explicitly mention monthly 80-hour community engagement requirement
- confidence_score between 0 and 1
- if confidence_score < {LOW_CONFIDENCE_THRESHOLD}, fallback_action must be FLAG_FOR_HUMAN_REVIEW, else AUTO_DECISION
""".strip()

    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        response = client.responses.create(
            model="gpt-4.1-mini",
            input=[
                {"role": "system", "content": [{"type": "input_text", "text": COMPASS_SYSTEM_MESSAGE}]},
                {"role": "user", "content": [{"type": "input_text", "text": prompt}]},
            ],
            temperature=0.2,
        )
        payload = parse_json_object(response.output_text)
        if not payload:
            return fallback_payload()

        conf = round(float(payload.get("confidence_score", 0.8)), 3)
        fallback = "FLAG_FOR_HUMAN_REVIEW" if conf < LOW_CONFIDENCE_THRESHOLD else "AUTO_DECISION"
        return {
            "deep_interpretation": payload.get(
                "deep_interpretation",
                "I completed an initial policy interpretation based on the available Pennsylvania 2026 context.",
            ),
            "action_guide": payload.get("action_guide", []),
            "legal_basis_items": payload.get("legal_basis_items", [default_basis]),
            "legal_ref": payload.get("legal_ref", default_ref),
            "guided_question": payload.get(
                "guided_question",
                "Would you like to begin the application process now?",
            ),
            "confidence_score": conf,
            "fallback_action": payload.get("fallback_action", fallback),
        }
    except Exception:
        return fallback_payload()


def generate_quick_review_reply(
    user_text: str,
    latest_review: Optional[Dict[str, Any]],
    policy: Dict[str, Any],
    legal_kb: List[Dict[str, Any]],
) -> str:
    api_key = get_openai_api_key()
    legal_hits = retrieve_legal_context(user_text, legal_kb, top_k=2)
    default_basis = policy["document_rules"]["legal_basis"]
    default_ref = policy["document_rules"]["legal_ref"]
    legal_basis = legal_hits[0].get("text", default_basis) if legal_hits else default_basis
    legal_ref = legal_hits[0].get("section", default_ref) if legal_hits else default_ref

    context = ""
    if latest_review:
        context = (
            f"最近一次文件识别摘要：{latest_review.get('summary', '')}\n"
            f"识别类型：{latest_review.get('doc_type', 'Unknown')}\n"
            f"建议动作：{latest_review.get('suggested_action', 'ask_more')}\n"
        )

    if not api_key:
        return (
            "I received your question. You can continue sharing how this document should be used or what changed, "
            "and I will organize the next steps."
            f"\n\nLegal Basis: {legal_basis} ({legal_ref})"
        )

    prompt = f"""
You are a friendly Pennsylvania social-benefits assistant in the "Quick Compliance Review" conversation.
Based on the user message, provide a short, actionable response (2-4 sentences) and keep conversational continuity.

User message: {user_text}
Context:
{context}

Return JSON only with fields:
answer, legal_basis, legal_ref
Preferred legal source:
legal_ref: {legal_ref}
legal_basis: {legal_basis}
""".strip()

    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        response = client.responses.create(
            model="gpt-4.1-mini",
            input=[
                {"role": "system", "content": [{"type": "input_text", "text": COMPASS_SYSTEM_MESSAGE}]},
                {"role": "user", "content": [{"type": "input_text", "text": prompt}]},
            ],
            temperature=0.2,
        )
        payload = parse_json_object(response.output_text)
        answer = payload.get("answer", "I noted your question. Please confirm whether this document should update 'My Personal Info'.")
        basis = payload.get("legal_basis", legal_basis)
        ref = payload.get("legal_ref", legal_ref)
        return f"{answer}\n\nLegal Basis: {basis} ({ref})"
    except Exception:
        return (
            "I understand your concern. Tell me whether you'd like to update 'My Personal Info' "
            "or continue uploading additional documents, and I'll keep assisting."
            f"\n\nLegal Basis: {legal_basis} ({legal_ref})"
        )


def parse_log_date(text: str) -> str:
    text = text.strip()
    if "today" in text.lower() or "今天" in text:
        return date.today().isoformat()
    m = re.search(r"(20\d{2}-\d{2}-\d{2})", text)
    if m:
        return m.group(1)
    m = re.search(r"(\d{1,2})/(\d{1,2})/((?:20)?\d{2})", text)
    if m:
        mm, dd, yy = m.groups()
        yy = f"20{yy}" if len(yy) == 2 else yy
        return f"{int(yy):04d}-{int(mm):02d}-{int(dd):02d}"
    return date.today().isoformat()


def parse_hours_log_entry(text: str, policy: Dict[str, Any], legal_kb: List[Dict[str, Any]]) -> Dict[str, Any]:
    decision = evaluate_activity_with_ai(text, policy, legal_kb)
    institution = decision.get("institution", "Unknown")
    if institution == "Unknown" and ("community center" in text.lower() or "社区中心" in text):
        institution = "PA Community Center"
    activity_type = decision.get("activity_type", "Community Engagement")
    content_map = {
        "Volunteer Service": "Volunteer activity",
        "Employment": "Employment activity",
        "Work Program or Training": "Training / work program activity",
        "Formal Education": "Education activity",
    }
    record = {
        "id": str(uuid4()),
        "date": parse_log_date(text),
        "content": content_map.get(activity_type, "Community engagement activity"),
        "hours": round(float(decision.get("duration_hours", extract_duration_hours(text) or 0.0)), 2),
        "institution": institution,
        "qualifies": bool(decision.get("qualifies", False)),
        "confidence_score": float(decision.get("confidence_score", 0.0)),
        "legal_basis": decision.get("legal_basis", policy["policy_meta"]["default_legal_basis"]),
        "legal_ref": decision.get("legal_ref", policy["policy_meta"]["default_legal_ref"]),
        "source_text": text,
    }
    return record


def calc_hours_from_logs(logs: List[Dict[str, Any]]) -> Tuple[float, float]:
    confirmed = 0.0
    provisional = 0.0
    for row in logs:
        if not row.get("qualifies", False):
            continue
        h = float(row.get("hours", 0.0))
        if float(row.get("confidence_score", 0.0)) >= LOW_CONFIDENCE_THRESHOLD:
            confirmed += h
        else:
            provisional += h
    return round(confirmed, 2), round(provisional, 2)


def render_hours_history_table(logs: List[Dict[str, Any]]) -> None:
    st.markdown("**History Records**")
    if not logs:
        st.info("No work-hour records yet.")
        return

    h1, h2, h3, h4, h5 = st.columns([1.1, 2.2, 1.0, 2.2, 0.8])
    h1.markdown("**Date**")
    h2.markdown("**Content**")
    h3.markdown("**Hours**")
    h4.markdown("**Institution**")
    h5.markdown("**Action**")

    delete_id = None
    for row in logs:
        c1, c2, c3, c4, c5 = st.columns([1.1, 2.2, 1.0, 2.2, 0.8])
        c1.write(row.get("date", ""))
        c2.write(row.get("content", ""))
        c3.write(f"{float(row.get('hours', 0.0)):.1f}h")
        c4.write(row.get("institution", ""))
        if c5.button("Delete", key=f"del_{row.get('id', '')}"):
            delete_id = row.get("id")

    if delete_id:
        st.session_state.hour_logs = [r for r in st.session_state.hour_logs if r.get("id") != delete_id]
        st.rerun()


def build_progress_followup_message(required_hours: float) -> str:
    confirmed, provisional = calc_hours_from_logs(st.session_state.hour_logs)
    remaining = max(0.0, required_hours - (confirmed + provisional))
    color, label = compliance_status(confirmed, provisional, required_hours)
    return (
        f"I updated your progress: {confirmed:.1f} confirmed hours and {provisional:.1f} provisional hours. "
        f"You still need {remaining:.1f} hours to reach the monthly goal. Current status: {label} ({color})."
    )


def maybe_warn_expiration(vault: Dict[str, Any]) -> None:
    warnings = []
    today = date.today()
    for d in vault.get("documents", []):
        exp = parse_date(d.get("expiration_date", ""))
        if exp and (exp - today).days <= 30:
            warnings.append(
                f"{d.get('filename', 'document')} expires on {exp.isoformat()} (<=30 days)."
            )
    if warnings:
        st.warning("Document expiration alerts:\n- " + "\n- ".join(warnings))


def render_business_module(vault: Dict[str, Any]) -> None:
    st.subheader("Business Module (Apply and Manage 3 Benefit Programs)")
    st.caption("Complete applications, case status updates, and document updates here.")
    biz_tabs = st.tabs(["My Health Coverage", "Family Food Support", "Emergency Living Funds"])

    with biz_tabs[0]:
        card_open()
        st.markdown("**My Health Coverage**")
        if st.button("Auto-fill Identity from My Personal Info", key="biz_med_autofill"):
            st.session_state.biz_med_name = vault.get("profile", {}).get("profile_name", "")
            st.session_state.biz_med_ssn = vault.get("profile", {}).get("ssn", "")
            dob_val = parse_date(vault.get("profile", {}).get("dob", ""))
            if dob_val:
                st.session_state.biz_med_dob = dob_val
            st.session_state.biz_med_address_proof_type = vault.get("profile", {}).get("address_proof_type", "Other") or "Other"
            st.session_state.biz_med_address_proof_note = vault.get("profile", {}).get("address_proof_note", "")
            st.session_state.biz_med_income_30d = float(vault.get("finances", {}).get("monthly_pretax_income", 0.0) or 0.0)
            st.session_state.biz_med_bank_assets = float(vault.get("finances", {}).get("bank_savings", 0.0) or 0.0)
            st.success("Identity fields were auto-filled from My Personal Info.")
        st.markdown("**1) Identity Verification**")
        st.text_input("Name", key="biz_med_name", value=vault.get("profile", {}).get("profile_name", ""))
        st.text_input("SSN", key="biz_med_ssn", placeholder="123-45-6789")
        st.date_input("Date of Birth", key="biz_med_dob")
        st.selectbox("Proof of Address Type", ["Lease", "Utility Bill", "ID Card", "Shelter Letter", "Other"], key="biz_med_address_proof_type")
        st.text_input("Address Proof ID/Notes", key="biz_med_address_proof_note")

        st.markdown("**2) 家庭构成确认**")
        st.number_input("家庭总人数", min_value=1, max_value=15, value=1, step=1, key="biz_med_household_size")
        st.number_input("受抚养子女数", min_value=0, max_value=12, value=0, step=1, key="biz_med_dependents")
        st.text_area("家庭成员说明（姓名/关系/年龄）", key="biz_med_household_members", height=80)

        st.markdown("**3) 收入与资源审查**")
        st.number_input("近30天税前工资总额 ($)", min_value=0.0, max_value=50000.0, value=0.0, step=50.0, key="biz_med_income_30d")
        st.number_input("银行存款总额 ($)", min_value=0.0, max_value=500000.0, value=0.0, step=100.0, key="biz_med_bank_assets")
        st.markdown("税前工资证明材料")
        st.file_uploader(
            "Upload Pretax Income Proof",
            type=["jpg", "jpeg", "png", "pdf"],
            accept_multiple_files=True,
            key="biz_med_income_material_upload",
        )

        st.markdown("银行存款证明材料")
        st.file_uploader(
            "Upload Bank Savings Proof",
            type=["jpg", "jpeg", "png", "pdf"],
            accept_multiple_files=True,
            key="biz_med_asset_material_upload",
        )
        st.checkbox("已提交近30天工资单", key="biz_med_doc_paystub")
        st.checkbox("已提交最新税务申报表", key="biz_med_doc_tax")

        st.markdown("**4) 豁免条件筛查**")
        st.checkbox("存在医学豁免（待审核）", key="biz_med_exempt_medical")
        st.checkbox("存在照护豁免（待审核）", key="biz_med_exempt_care")
        st.selectbox("年龄段", ["19-64", "65+", "<19"], key="biz_med_age")
        if st.session_state.get("biz_med_age") == "19-64":
            st.markdown("**特别要求：社区参与计划（19-64岁）**")
            st.text_area(
                "社区参与计划（活动类型、机构、每周小时数）",
                key="biz_med_community_plan",
                height=90,
                placeholder="例如：每周在社区中心志愿服务10小时，持续3个月。",
            )

        st.selectbox("案件状态", ["Draft", "Submitted", "Under Review", "Approved", "Denied"], key="biz_med_status")
        st.text_area("备注/跟进事项", key="biz_med_notes", height=80)
        if st.button("保存医疗保障案件", key="biz_med_save"):
            medicaid_snapshot = {
                "name": st.session_state.get("biz_med_name", ""),
                "ssn": st.session_state.get("biz_med_ssn", ""),
                "age_band": st.session_state.get("biz_med_age", ""),
                "household_size": st.session_state.get("biz_med_household_size", 1),
                "income_30d": st.session_state.get("biz_med_income_30d", 0.0),
                "has_paystub": st.session_state.get("biz_med_doc_paystub", False),
                "has_tax_return": st.session_state.get("biz_med_doc_tax", False),
                "status": st.session_state.get("biz_med_status", "Draft"),
            }
            st.success("医疗保障案件已保存（原型状态）。")
            st.json(medicaid_snapshot)
        card_close()

    with biz_tabs[1]:
        card_open()
        st.markdown("**Family Food Support**")
        if st.button("Auto-fill Identity from My Personal Info", key="biz_snap_autofill_identity"):
            st.session_state.biz_snap_name = vault.get("profile", {}).get("profile_name", "")
            st.session_state.biz_snap_ssn = vault.get("profile", {}).get("ssn", "")
            dob_val = parse_date(vault.get("profile", {}).get("dob", ""))
            if dob_val:
                st.session_state.biz_snap_dob = dob_val
            st.session_state.biz_snap_address_proof_type = vault.get("profile", {}).get("address_proof_type", "Other") or "Other"
            st.session_state.biz_snap_address_proof_note = vault.get("profile", {}).get("address_proof_note", "")
            st.success("Identity fields were auto-filled from My Personal Info.")
        st.markdown("**1) Identity Verification**")
        st.text_input("Name", key="biz_snap_name", value=vault.get("profile", {}).get("profile_name", ""))
        st.text_input("SSN", key="biz_snap_ssn", placeholder="123-45-6789")
        st.date_input("Date of Birth", key="biz_snap_dob")
        st.selectbox(
            "Proof of Address Type",
            ["Lease", "Utility Bill", "ID Card", "Shelter Letter", "Other"],
            key="biz_snap_address_proof_type",
        )
        st.text_input("Address Proof ID/Notes", key="biz_snap_address_proof_note")
        st.markdown("**2) Income vs Expenses**")
        st.number_input("Total Pretax Monthly Income (All Household Members) ($)", min_value=0.0, max_value=100000.0, value=1600.0, step=50.0, key="biz_snap_income")
        st.number_input("每月房租/房贷支出 ($)", min_value=0.0, max_value=20000.0, value=0.0, step=50.0, key="biz_snap_housing")
        st.number_input("每月水电燃气支出 ($)", min_value=0.0, max_value=5000.0, value=0.0, step=20.0, key="biz_snap_utilities")
        st.number_input("照顾老人或儿童开支 ($)", min_value=0.0, max_value=10000.0, value=0.0, step=20.0, key="biz_snap_care_cost")
        st.file_uploader(
            "Upload Income and Expense Proof",
            type=["jpg", "jpeg", "png", "pdf"],
            accept_multiple_files=True,
            key="biz_snap_income_expense_upload",
        )
        snap_expense_total = (
            st.session_state.get("biz_snap_housing", 0.0)
            + st.session_state.get("biz_snap_utilities", 0.0)
            + st.session_state.get("biz_snap_care_cost", 0.0)
        )
        st.metric("Total Monthly Expenses (for comparison)", f"${snap_expense_total:,.2f}")

        st.markdown("**3) Asset Check (Vehicle/Savings)**")
        st.number_input("Vehicle Count", min_value=0, max_value=10, value=0, step=1, key="biz_snap_vehicle_count")
        st.number_input("Total Vehicle Value ($)", min_value=0.0, max_value=500000.0, value=0.0, step=100.0, key="biz_snap_vehicle_value")
        st.number_input("Total Savings ($)", min_value=0.0, max_value=500000.0, value=0.0, step=100.0, key="biz_snap_savings")
        st.file_uploader(
            "Upload Asset Proof (Vehicle/Savings)",
            type=["jpg", "jpeg", "png", "pdf"],
            accept_multiple_files=True,
            key="biz_snap_asset_upload",
        )

        st.markdown("**4) Work Requirement Check**")
        st.selectbox("当前工作状态", ["Employed", "Unemployed", "In Training", "Exempt"], key="biz_snap_work_status")
        st.number_input("每周工作/培训小时", min_value=0.0, max_value=80.0, value=0.0, step=1.0, key="biz_snap_work_hours")
        st.file_uploader(
            "Upload Work Requirement Proof",
            type=["jpg", "jpeg", "png", "pdf"],
            accept_multiple_files=True,
            key="biz_snap_work_requirement_upload",
        )

        st.number_input("家庭人数", min_value=1, max_value=12, value=2, step=1, key="biz_snap_household")
        st.selectbox("案件状态", ["Draft", "Submitted", "Under Review", "Approved", "Denied"], key="biz_snap_status")
        st.text_area("收入波动说明", key="biz_snap_notes", height=80)
        if st.button("保存粮食援助案件", key="biz_snap_save"):
            snap_snapshot = {
                "household": st.session_state.get("biz_snap_household", 2),
                "income": st.session_state.get("biz_snap_income", 0.0),
                "expenses": snap_expense_total,
                "vehicle_count": st.session_state.get("biz_snap_vehicle_count", 0),
                "savings": st.session_state.get("biz_snap_savings", 0.0),
                "work_status": st.session_state.get("biz_snap_work_status", "Unemployed"),
                "status": st.session_state.get("biz_snap_status", "Draft"),
            }
            st.success("粮食援助案件已保存（原型状态）。")
            st.json(snap_snapshot)
        card_close()

    with biz_tabs[2]:
        card_open()
        st.markdown("**Emergency Living Funds**")
        if st.button("Auto-fill Identity from My Personal Info", key="biz_cash_autofill_identity"):
            st.session_state.biz_cash_name = vault.get("profile", {}).get("profile_name", "")
            st.session_state.biz_cash_ssn = vault.get("profile", {}).get("ssn", "")
            dob_val = parse_date(vault.get("profile", {}).get("dob", ""))
            if dob_val:
                st.session_state.biz_cash_dob = dob_val
            st.session_state.biz_cash_address_proof_type = vault.get("profile", {}).get("address_proof_type", "Other") or "Other"
            st.session_state.biz_cash_address_proof_note = vault.get("profile", {}).get("address_proof_note", "")
            st.success("Identity fields were auto-filled from My Personal Info.")
        st.markdown("**1) Identity Verification**")
        st.text_input("Name", key="biz_cash_name", value=vault.get("profile", {}).get("profile_name", ""))
        st.text_input("SSN", key="biz_cash_ssn", placeholder="123-45-6789")
        st.date_input("Date of Birth", key="biz_cash_dob")
        st.selectbox(
            "Proof of Address Type",
            ["Lease", "Utility Bill", "ID Card", "Shelter Letter", "Other"],
            key="biz_cash_address_proof_type",
        )
        st.text_input("Address Proof ID/Notes", key="biz_cash_address_proof_note")
        st.markdown("**2) Child Information Check**")
        st.number_input("子女人数", min_value=0, max_value=12, value=0, step=1, key="biz_cash_children_count")
        st.text_area("子女信息（姓名/年龄/就学状态）", key="biz_cash_children_info", height=80)

        st.markdown("**3) Work and Training Plan Agreement**")
        st.text_input("当前就业项目/培训项目", key="biz_cash_program")
        st.selectbox("职业技能状态", ["No Formal Skill", "Basic Skill", "Certified", "Advanced"], key="biz_cash_skill_level")
        st.text_area("求职意向与目标岗位", key="biz_cash_job_intent", height=70)
        st.file_uploader(
            "Upload Work and Training Plan Documents",
            type=["jpg", "jpeg", "png", "pdf"],
            accept_multiple_files=True,
            key="biz_cash_work_training_upload",
        )

        st.markdown("**4) Resource Limit Check**")
        st.number_input("现金与存款资源总额 ($)", min_value=0.0, max_value=500000.0, value=0.0, step=100.0, key="biz_cash_resources")
        st.number_input("过去60个月内领取援助月份数", min_value=0, max_value=60, value=0, step=1, key="biz_cash_history_60m")
        st.file_uploader(
            "Upload Resource Limit Proof",
            type=["jpg", "jpeg", "png", "pdf"],
            accept_multiple_files=True,
            key="biz_cash_resource_limit_upload",
        )
        st.selectbox("Employment Status", ["Unemployed", "Part-time", "Full-time", "In Training"], key="biz_cash_employment")
        st.selectbox("案件状态", ["Draft", "Submitted", "Under Review", "Approved", "Denied"], key="biz_cash_status")
        st.text_area("个案经理备注", key="biz_cash_notes", height=80)
        if st.button("保存现金救助案件", key="biz_cash_save"):
            tanf_snapshot = {
                "children_count": st.session_state.get("biz_cash_children_count", 0),
                "program": st.session_state.get("biz_cash_program", ""),
                "resource_total": st.session_state.get("biz_cash_resources", 0.0),
                "history_60m": st.session_state.get("biz_cash_history_60m", 0),
                "status": st.session_state.get("biz_cash_status", "Draft"),
            }
            st.success("现金救助案件已保存（原型状态）。")
            st.json(tanf_snapshot)
        card_close()


def render_ai_helper_module(policy: Dict[str, Any], vault: Dict[str, Any], required_hours: float) -> None:
    st.subheader("My AI Assistant")
    st.caption("AI outputs are decision support only; low-confidence cases are routed to human review.")
    ai_tabs = st.tabs(
        [
            "Policy Guide",
            "Quick Compliance Review",
            "My Progress Tracker",
        ]
    )

    with ai_tabs[0]:
        card_open(ai_zone=True)
        st.markdown("**Policy Guide**")
        st.caption("Pennsylvania policies can change often. Ask directly, for example: 'I moved to Philadelphia recently, what documents should I update?' or 'My child is turning 14, will my benefits change?'")
        for msg in st.session_state.policy_chat:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

        question = st.chat_input("Ask your policy question directly...", key="policy_chat_input")
        if question:
            st.session_state.policy_chat.append({"role": "user", "content": question})
            guidance = run_with_ai_pulse(
                "Reviewing policy details...",
                generate_policy_guidance,
                question,
                policy,
                st.session_state.legal_kb,
            )
            steps = guidance.get("action_guide", [])
            legal_items = guidance.get("legal_basis_items", [])
            step_lines = "\n".join(f"- {x}" for x in steps if x)
            legal_lines = "\n".join(f"- {x}" for x in legal_items if x)
            assistant_text = (
                f"{guidance.get('deep_interpretation', '')}\n\n"
                f"Here are practical next steps I can help you with right now:\n"
                f"{step_lines if step_lines else '- Please provide the key required documents.'}\n\n"
                f"To support this guidance, I relied on:\n"
                f"{legal_lines if legal_lines else '- No legal basis provided.'}\n"
                f"- Reference: {guidance.get('legal_ref', '')}\n\n"
                f"{guidance.get('guided_question', 'Would you like to begin the application process now?')}"
            )
            if guidance.get("fallback_action") == "FLAG_FOR_HUMAN_REVIEW":
                assistant_text += "\n\nHelpful Tip: This question has uncertainty; consider contacting your case officer for manual confirmation."
            st.session_state.policy_chat.append({"role": "assistant", "content": assistant_text})
            st.rerun()
        card_close()

    with ai_tabs[1]:
        card_open(ai_zone=True)
        st.markdown("**Quick Compliance Review**")
        st.caption("Just upload a photo. Whether it is a payslip or activity proof, I will check completeness to reduce rework.")
        for msg in st.session_state.quick_review_chat:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

        uploaded_files = st.file_uploader(
            "上传新材料（可多次添加，不会覆盖旧材料）",
            type=["jpg", "jpeg", "png", "pdf"],
            accept_multiple_files=True,
            key="ai_file_upload_multi",
        )

        added_count = 0
        if uploaded_files:
            existing_hashes = {m.get("file_hash", "") for m in st.session_state.quick_review_materials}
            for f in uploaded_files:
                file_bytes = f.getvalue()
                file_hash = hashlib.sha256(file_bytes).hexdigest()
                if file_hash in existing_hashes:
                    continue
                st.session_state.quick_review_materials.append(
                    {
                        "id": str(uuid4()),
                        "filename": f.name,
                        "mime_type": f.type or "application/octet-stream",
                        "size": len(file_bytes),
                        "file_hash": file_hash,
                        "bytes_b64": base64.b64encode(file_bytes).decode("utf-8"),
                    }
                )
                existing_hashes.add(file_hash)
                added_count += 1
        if added_count > 0:
            st.success(f"已添加 {added_count} 份新材料。")

        if st.session_state.quick_review_materials:
            st.markdown("**已上传材料**")
            for material in list(reversed(st.session_state.quick_review_materials)):
                c1, c2 = st.columns([3.2, 1.3])
                with c1:
                    st.write(f"{material.get('filename')}  ({material.get('size', 0)} bytes)")
                with c2:
                    if st.button("读取到对话", key=f"read_mat_{material['id']}"):
                        file_bytes = base64.b64decode(material.get("bytes_b64", ""))
                        doc_decision = run_with_ai_pulse(
                            "Reading your document...",
                            analyze_document_conversational,
                            file_name=material.get("filename", "uploaded_file"),
                            mime=material.get("mime_type", "application/octet-stream"),
                            file_bytes=file_bytes,
                            policy=policy,
                            legal_kb=st.session_state.legal_kb,
                            vault=vault,
                        )
                        st.session_state.last_doc_review = doc_decision
                        doc_compliance_status = str(doc_decision.get("compliance_status", "needs_review")).lower()
                        reusable_for = [str(x) for x in (doc_decision.get("reusable_for") or []) if str(x).strip()]
                        non_compliance_reasons = [
                            str(x) for x in (doc_decision.get("non_compliance_reasons") or []) if str(x).strip()
                        ]
                        missing_items = [str(x) for x in (doc_decision.get("missing_items") or []) if str(x).strip()]
                        compliance_lines: List[str] = []
                        if doc_compliance_status == "compliant":
                            if reusable_for:
                                compliance_lines.append(
                                    "This document appears compliant and can be reused for: "
                                    + ", ".join(reusable_for)
                                    + "."
                                )
                            else:
                                compliance_lines.append("This document appears compliant for the current review step.")
                        else:
                            compliance_lines.append("This document is not yet fully compliant for submission.")
                            if non_compliance_reasons:
                                compliance_lines.append("What is not meeting requirements:")
                                compliance_lines.extend([f"- {item}" for item in non_compliance_reasons])
                            if missing_items:
                                compliance_lines.append("What is still missing:")
                                compliance_lines.extend([f"- {item}" for item in missing_items])
                        assistant_text = (
                            f"{doc_decision.get('summary', 'I have reviewed this document.')}\n\n"
                            f"{chr(10).join(compliance_lines)}\n\n"
                            f"{doc_decision.get('question_to_user', 'Would you like me to continue with the next step?')}\n\n"
                            f"Legal Basis: {doc_decision.get('legal_basis', '')} ({doc_decision.get('legal_ref', '')})"
                        )
                        if doc_decision.get("fallback_action") == "FLAG_FOR_HUMAN_REVIEW":
                            assistant_text += "\n\nHelpful Tip: I recommend a case officer re-check this document once."
                        st.session_state.quick_review_chat.append({"role": "assistant", "content": assistant_text})
                        st.rerun()

        followup = st.chat_input("Ask follow-up questions about this document...", key="quick_review_chat_input")
        if followup:
            st.session_state.quick_review_chat.append({"role": "user", "content": followup})
            answer = run_with_ai_pulse(
                "Thinking through your follow-up...",
                generate_quick_review_reply,
                user_text=followup,
                latest_review=st.session_state.get("last_doc_review"),
                policy=policy,
                legal_kb=st.session_state.legal_kb,
            )
            st.session_state.quick_review_chat.append({"role": "assistant", "content": answer})
            st.rerun()
        card_close()

    with ai_tabs[2]:
        card_open(ai_zone=True)
        st.markdown("**My Progress Tracker**")
        st.caption("For the 2026 rule, I help track monthly 80-hour progress and what remains toward your goal.")
        for msg in st.session_state.progress_chat:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

        pending = st.session_state.get("pending_hour_log")
        if pending:
            st.info("Please confirm whether to add this record to your progress:")
            st.write(f"Date: {pending.get('date')}")
            st.write(f"Content: {pending.get('content')}")
            st.write(f"Hours: {pending.get('hours')} hours")
            st.write(f"Institution: {pending.get('institution')}")
            st.caption(f"Legal Basis: {pending.get('legal_basis')} ({pending.get('legal_ref')})")
            p1, p2 = st.columns(2)
            with p1:
                if st.button("Confirm Add", key="hours_confirm_btn"):
                    st.session_state.hour_logs.append(pending)
                    st.session_state.pending_hour_log = None
                    st.session_state.progress_chat.append(
                        {
                            "role": "assistant",
                            "content": "Record added. " + build_progress_followup_message(required_hours),
                        }
                    )
                    st.rerun()
            with p2:
                if st.button("Not This Time", key="hours_cancel_btn"):
                    st.session_state.pending_hour_log = None
                    st.session_state.progress_chat.append(
                        {"role": "assistant", "content": "Okay, I will not add this record now. You can describe the next activity."}
                    )
                    st.rerun()

        progress_input = st.chat_input("Tell me directly: what activity and how many hours today...", key="progress_chat_input")
        if progress_input:
            st.session_state.progress_chat.append({"role": "user", "content": progress_input})
            parsed = run_with_ai_pulse(
                "Parsing your activity record...",
                parse_hours_log_entry,
                progress_input,
                policy,
                st.session_state.legal_kb,
            )
            if parsed["hours"] <= 0:
                st.session_state.progress_chat.append(
                    {
                        "role": "assistant",
                        "content": "I could not detect valid hours yet. Please include 'X hours', for example: 'I volunteered 3 hours today.'",
                    }
                )
            else:
                st.session_state.pending_hour_log = parsed
                st.session_state.progress_chat.append(
                    {
                        "role": "assistant",
                        "content": (
                            "I parsed a new activity. Please confirm whether to save it:\n\n"
                            f"Date: {parsed.get('date')}\n\n"
                            f"Content: {parsed.get('content')}\n\n"
                            f"Hours: {parsed.get('hours')} hours\n\n"
                            f"Institution: {parsed.get('institution')}\n\n"
                            f"Legal Basis: {parsed.get('legal_basis')} ({parsed.get('legal_ref')})"
                        ),
                    }
                )
            st.rerun()

        confirmed, provisional = calc_hours_from_logs(st.session_state.hour_logs)
        color, label = compliance_status(confirmed, provisional, required_hours)
        progress_pct = min(1.0, confirmed / required_hours if required_hours else 0.0)
        st.progress(progress_pct)
        st.metric("Confirmed Qualifying Hours", confirmed)
        st.metric("Provisional (Needs Human Review)", provisional)
        st.metric("Monthly Requirement", required_hours)
        st.markdown(f"**Status Indicator:** [{color}: {label}]")
        render_hours_history_table(st.session_state.hour_logs)
        card_close()



def main() -> None:
    st.set_page_config(page_title="COMPASS 2.0 Prototype", layout="wide")
    policy = load_rules()
    required_hours = float(policy["policy_meta"].get("monthly_requirement_hours", 80))

    if "legal_kb" not in st.session_state:
        st.session_state.legal_kb = load_legal_kb()
    if "policy_chat" not in st.session_state:
        st.session_state.policy_chat = [
            {
                "role": "assistant",
                "content": "Hello, I am your policy guide assistant. Share life changes directly and I will provide actionable policy guidance.",
            }
        ]
    if "hour_logs" not in st.session_state:
        st.session_state.hour_logs = []
    if "pending_hour_log" not in st.session_state:
        st.session_state.pending_hour_log = None
    if "last_doc_review" not in st.session_state:
        st.session_state.last_doc_review = None
    if "quick_review_chat" not in st.session_state:
        st.session_state.quick_review_chat = [
            {
                "role": "assistant",
                "content": "Hello, I am your quick compliance assistant. Upload documents and I will explain what I see, then guide you step by step.",
            }
        ]
    if "quick_review_materials" not in st.session_state:
        st.session_state.quick_review_materials = []
    if "progress_chat" not in st.session_state:
        st.session_state.progress_chat = [
            {
                "role": "assistant",
                "content": "Hello, I am your progress assistant. Tell me what activity you did today and how long, and I will update your records.",
            }
        ]
    if "current_income" not in st.session_state:
        st.session_state.current_income = 2200.0
    if "household_size_for_cliff" not in st.session_state:
        st.session_state.household_size_for_cliff = 2
    if "latest_resource_snapshot" not in st.session_state:
        st.session_state.latest_resource_snapshot = None
    if "intro_seen" not in st.session_state:
        st.session_state.intro_seen = False
    st.session_state.ui_lang = "en"
    apply_streamlit_i18n_hooks()
    apply_ui_theme()

    if not st.session_state.intro_seen:
        render_intro_page()
        return

    st.title("COMPASS 2.0 - Pennsylvania Smart Benefits Navigation (Prototype)")
    st.caption("For reference only. Final decisions are made by CAO officers.")

    vault = load_vault()
    with st.sidebar:
        st.markdown("### Main Navigation")
        selected_section = st.radio(
            "sections",
            ["business", "ai", "personal"],
            format_func=lambda x: {
                "business": "Apply for Care & Support",
                "ai": "My AI Assistant",
                "personal": "My Personal Info",
            }.get(x, x),
            key="main_section_nav",
            label_visibility="collapsed",
        )

    if selected_section == "business":
        render_business_module(vault)
    elif selected_section == "ai":
        render_ai_helper_module(policy, vault, required_hours)
    else:
        render_personal_info_page(vault, required_hours)


if __name__ == "__main__":
    main()
