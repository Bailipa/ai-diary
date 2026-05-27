"""Distilled CS career wisdom from open-source knowledge bases.

Sources:
  - github.com/nilbuild/developer-roadmap (355k stars)
  - github.com/charlax/professional-programming (51k stars)
  - github.com/mtdvio/every-programmer-should-know (99k stars)
  - github.com/ryanburgess/engineer-manager (10.7k stars)
  - github.com/jlevy/og-equity-compensation (11.5k stars)
"""

CAREER_WISDOM = {
    "growth_principles": [
        "技术深度决定下限，沟通能力和商业理解决定上限",
        "职业成长不是线性的——平台期是正常的，关键在于识别何时需要突破",
        "T 型人才策略：前 5 年扩展广度，之后选择一个方向深度专精",
        "每年至少做一件让简历变厚的事（开源贡献、技术演讲、系统重构、跨团队项目）",
        "最危险的时刻不是失败，而是连续成功后的自满",
        "技术债不可怕，可怕的是不知道自己在欠债、不知道欠了多少",
        "代码写得少的人往往是团队里最值钱的人——他们在做决策、消除歧义、降低风险",
        "主动展示工作成果和被动等待认可之间的差距，往往就是晋升速度的差距",
    ],
    "key_decisions": {
        "ic_vs_management": {
            "title": "IC 路线 vs 管理路线",
            "description": "这是 CS 职业生涯中最大的分叉。两条路都可以走到顶尖（Principal Engineer vs VP Engineering），关键是认清自己的偏好——你喜欢解决人的问题还是技术的问题？",
            "considerations": [
                "管理路线：需要享受开会、1-on-1、绩效评估、向上管理",
                "IC 路线：需要持续深耕技术深度和广度，培养跨组织影响力",
                "可以先尝试 tech lead 或 mentoring 角色来测试管理倾向",
                "切换成本随年限增加，但并非不可逆",
            ],
            "sources": ["engineer-manager", "professional-programming"],
        },
        "bigco_vs_startup": {
            "title": "大厂 vs 创业公司",
            "description": "大厂给稳定、深度和成长体系；创业公司给广度、自主权和股权杠杆。不同阶段适合不同选择。",
            "considerations": [
                "职业早期去大厂建立规范和视野，中后期去创业公司放大影响力",
                "创业公司的股权期望值需要理性评估（参考 og-equity-compensation）",
                "大厂的晋升体系像一个游戏，学会玩才能赢",
            ],
            "sources": ["og-equity-compensation", "professional-programming"],
        },
        "generalist_vs_specialist": {
            "title": "通才 vs 专精",
            "description": "前 5 年建议广度优先（T 型人才），之后选择一个方向深度专精。过早专精可能让你错过发现真正兴趣的机会。",
            "considerations": [
                "通才优势：可以连接不同领域，做架构/技术管理",
                "专精优势：特定领域专家价值高（数据库、安全、ML 等）",
                "市场的专精需求是动态变化的（如 Rust、AI 工程化）",
            ],
            "sources": ["developer-roadmap"],
        },
    },
    "compensation_literacy": {
        "title": "薪酬素养",
        "principles": [
            "了解期权和 RSU 的区别——期权需要行权，RSU 直接归属",
            "83(b) 选举可以在早期行权时锁定税务基础，对创业公司员工至关重要",
            "ISO vs NSO：激励型期权和非法定期权的税务处理完全不同",
            "离职时注意行权窗口期（通常 90 天），错过可能损失所有期权价值",
            "谈薪时总包（TC）不等于现金——评估股权部分的风险折扣",
            "每次跳槽是重新定价的最佳时机，内部涨薪通常跑不赢通胀",
        ],
        "sources": ["og-equity-compensation"],
    },
    "student_advice": {
        "title": "给软件工程专业学生的建议",
        "principles": [
            "课程是下限，自驱是上限——老师教的足以毕业，但不足以脱颖",
            "尽早动手做项目：把课堂知识变成可运行的代码，GitHub 绿点比成绩单更有说服力",
            "培养信息搜索和阅读英文文档的能力，这比任何一门编程语言都重要",
            "刷算法题不必焦虑——大二暑假开始系统刷 LeetCode 完全来得及",
            "竞赛（ACM/蓝桥杯等）是练算法思维的捷径，但不必沉迷——项目经验更稀缺",
            "开源贡献不一定要写核心代码——修文档、提 issue、帮忙 review 都是好的开始",
            "找到比你高 1-2 级的学长学姐聊聊，他们的经验比网络教程更接地气",
        ],
    },
    "skill_roadmap": {
        "fundamentals": ["数据结构与算法", "操作系统", "计算机网络", "数据库原理", "计算机组成原理", "软件工程概论"],
        "frontend": ["HTML/CSS/JS 基础", "React/Vue 框架", "性能优化", "工程化（Webpack/Vite）", "跨平台（React Native/Flutter）"],
        "backend": ["数据库设计", "API 设计（REST/GraphQL）", "分布式系统", "性能调优", "消息队列/事件驱动"],
        "devops": ["CI/CD", "容器化（Docker/K8s）", "监控告警", "IaC（Terraform）", "云平台（AWS/GCP/Azure）"],
        "ai_ml": ["数学基础（线性代数/概率论）", "ML 框架（PyTorch/TensorFlow）", "数据工程", "模型部署（MLOps）", "LLM 应用开发"],
        "architecture": ["系统设计", "微服务/单体权衡", "数据密集型应用", "DDD", "技术选型决策"],
        "management": ["1-on-1 教练", "绩效管理", "项目排期", "冲突解决", "组织设计"],
        "security": ["Web 安全（OWASP）", "加密算法", "认证授权", "安全审计", "合规（GDPR/SOC2）"],
    },
    "mental_health": [
        "冒名顶替综合征（Imposter Syndrome）在程序员中极其普遍，你不是一个人",
        "职业倦怠（Burnout）的早期信号：对曾经热爱的事情失去兴趣、持续疲劳、愤世嫉俗",
        "设定边界是高级技能——学会在非工作时间说「不」",
        "定期切换上下文（如业余项目、运动、社交）有助于长期职业续航",
    ],
    "communication": [
        "随着职级提升，编码时间占比下降，沟通、文档、决策时间占比上升——这不是退步，是必然",
        "写设计文档的价值远超写代码——好的设计文档能消除 90% 的返工",
        "向上管理：定期同步进展、提前暴露风险、量化自己的贡献",
        "Code Review 是 mentor 新人的最佳途径，也是提升自己代码质量的镜子",
    ],
}

CAREER_STAGE_QUESTIONS = {
    "student": {
        "name": "学生阶段（在校）",
        "focus": ["课程基础", "方向探索", "项目积累", "实习准备", "竞赛/开源"],
        "questions": [
            "最近在学什么课程或技术？有没有觉得特别有意思的？",
            "目前比较倾向哪个方向？前端、后端、AI 还是其他？",
            "有在做什么个人项目或者课程设计吗？",
            "参加过技术竞赛或开源贡献吗？感觉如何？",
            "有考虑过实习的事吗？想找什么方向的？",
        ],
    },
    "entry": {
        "name": "入门期（0-2年）",
        "focus": ["学习习惯", "基础技术栈", "找到 mentor", "建立职业身份"],
        "questions": [
            "目前在学什么技术？遇到什么卡点？",
            "工作中有 mentor 或可以参考的前辈吗？",
            "最近的 code review 中学到了什么？",
            "有参与开源项目或 side project 吗？",
        ],
    },
    "growth": {
        "name": "成长期（2-5年）",
        "focus": ["技术深度", "系统设计能力", "开始指导新人", "独立负责模块"],
        "questions": [
            "最近在技术上做了哪些有深度的探索？",
            "是否开始承担一些技术决策的责任？",
            "有指导过新人或实习生吗？感觉如何？",
            "当前的技术栈足够支撑 3 年后的市场需求吗？",
        ],
    },
    "maturity": {
        "name": "成熟期（5-10年）",
        "focus": ["IC vs 管理选择", "技术影响力", "跨团队协作", "个人品牌"],
        "questions": [
            "最近在思考 IC 路线还是管理路线？",
            "你现在的技术决策影响力覆盖了多大范围？",
            "外部是否有技术分享、开源贡献的机会？",
            "对自己的薪酬结构了解吗？在合理区间吗？",
        ],
    },
    "transcend": {
        "name": "超越期（10年+）",
        "focus": ["行业影响", "组织建设", "独立/创业", "FIRE 规划"],
        "questions": [
            "对行业产生了哪些影响？还想创造什么？",
            "未来 5 年希望自己处于什么位置？",
            "是否有独立开发或创业的想法？",
            "财务独立进度如何？",
        ],
    },
}


def detect_career_stage(years_of_experience: float) -> str:
    if years_of_experience <= 0:
        return "student"
    elif years_of_experience <= 2:
        return "entry"
    elif years_of_experience <= 5:
        return "growth"
    elif years_of_experience <= 10:
        return "maturity"
    else:
        return "transcend"


def get_stage_questions(stage: str) -> list:
    stage_data = CAREER_STAGE_QUESTIONS.get(stage, CAREER_STAGE_QUESTIONS["growth"])
    return stage_data["questions"]


def get_stage_focus(stage: str) -> list:
    stage_data = CAREER_STAGE_QUESTIONS.get(stage, CAREER_STAGE_QUESTIONS["growth"])
    return stage_data["focus"]
