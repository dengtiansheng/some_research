-- 三分钟热情项目管理系统 - 数据库初始化脚本（重构版）
-- 创建时间: 2025-11-13
-- 重构时间: 2025-12-13
-- 重构说明: 使用统一的projects表替代原来的incubator、active_experiments、archive三个表

-- 创建数据库（如果不存在）
CREATE DATABASE IF NOT EXISTS `threemins` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

USE `threemins`;

-- 统一的项目表（替代原来的incubator、active_experiments、archive三个表）
-- 通过status字段区分：'concept'（概念/孵化池）、'active'（进行中实验）、'archived'（已归档）
CREATE TABLE IF NOT EXISTS `projects` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `idea` TEXT NOT NULL COMMENT '想法内容',
    `notes` TEXT COMMENT '备注（概念阶段使用）',
    `goal` TEXT COMMENT '目标（实验和归档阶段使用）',
    `budget` DECIMAL(10, 2) DEFAULT 0.00 COMMENT '预算（实验阶段使用）',
    `start_date` DATE COMMENT '开始日期（实验和归档阶段使用）',
    `end_date` DATE COMMENT '结束日期（实验和归档阶段使用）',
    `duration_days` INT DEFAULT 21 COMMENT '持续天数（实验阶段使用）',
    `completed_at` DATETIME COMMENT '完成时间（归档阶段使用）',
    `skill_learned` TEXT COMMENT '学到的技能（归档阶段使用）',
    `experience` TEXT COMMENT '过程体验（归档阶段使用）',
    `connection` TEXT COMMENT '连接可能性（归档阶段使用）',
    `next_action` TEXT COMMENT '下一步最小行动',
    `last_progress_at` DATETIME COMMENT '最后一次推进时间',
    `wake_at` DATE COMMENT '暂停后重新唤醒日期',
    `outcome` VARCHAR(30) COMMENT '结束类型：completed-完成, validated-已验证, dropped-停止',
    `conclusion` TEXT COMMENT '这次探索得到的结论',
    `status` VARCHAR(20) NOT NULL DEFAULT 'concept' COMMENT '状态：concept-概念/孵化池, active-进行中实验, archived-已归档',
    `created_at` DATETIME NOT NULL COMMENT '创建时间',
    `updated_at` DATETIME NOT NULL COMMENT '更新时间',
    INDEX `idx_status` (`status`),
    INDEX `idx_created_at` (`created_at`),
    INDEX `idx_end_date` (`end_date`),
    INDEX `idx_completed_at` (`completed_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='统一项目表';

-- 进度记录表（统一引用projects表）
CREATE TABLE IF NOT EXISTS `progress_notes` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `project_id` INT NOT NULL COMMENT '项目ID（引用projects表）',
    `note` TEXT NOT NULL COMMENT '进度记录内容',
    `created_at` DATETIME NOT NULL COMMENT '记录时间',
    FOREIGN KEY (`project_id`) REFERENCES `projects`(`id`) ON DELETE CASCADE,
    INDEX `idx_project_id` (`project_id`),
    INDEX `idx_created_at` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='项目进度记录';

-- 独立的90天商业验证模块
CREATE TABLE IF NOT EXISTS `business_experiments` (
    `id` INT AUTO_INCREMENT PRIMARY KEY, `name` VARCHAR(200) NOT NULL,
    `customer` VARCHAR(300) NOT NULL, `pain` TEXT NOT NULL, `offer_text` TEXT NOT NULL,
    `price` DECIMAL(10,2) DEFAULT 0, `target_customers` INT DEFAULT 10,
    `target_revenue` DECIMAL(12,2) DEFAULT 5000, `start_date` DATE NOT NULL,
    `end_date` DATE NOT NULL, `status` VARCHAR(20) DEFAULT 'active', `decision` VARCHAR(20),
    `created_at` DATETIME NOT NULL, `updated_at` DATETIME NOT NULL,
    INDEX `idx_business_status` (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `business_checkins` (
    `id` INT AUTO_INCREMENT PRIMARY KEY, `experiment_id` INT NOT NULL, `checkin_date` DATE NOT NULL,
    `contacts` INT DEFAULT 0, `interviews` INT DEFAULT 0, `offers` INT DEFAULT 0,
    `paid_customers` INT DEFAULT 0, `revenue` DECIMAL(12,2) DEFAULT 0,
    `evidence` TEXT, `next_action` TEXT, `created_at` DATETIME NOT NULL,
    FOREIGN KEY (`experiment_id`) REFERENCES `business_experiments`(`id`) ON DELETE CASCADE,
    INDEX `idx_checkin_experiment_date` (`experiment_id`, `checkin_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `business_reviews` (
    `id` INT AUTO_INCREMENT PRIMARY KEY, `experiment_id` INT NOT NULL, `review_date` DATE NOT NULL,
    `repeated_pain` TEXT, `customer_behavior` TEXT, `biggest_risk` TEXT,
    `next_test` TEXT NOT NULL, `decision` VARCHAR(20) NOT NULL, `created_at` DATETIME NOT NULL,
    FOREIGN KEY (`experiment_id`) REFERENCES `business_experiments`(`id`) ON DELETE CASCADE,
    INDEX `idx_review_experiment_date` (`experiment_id`, `review_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 私人行动教练（旧版每日三行动，保留不再使用）
CREATE TABLE IF NOT EXISTS `life_actions` (
    `id` INT AUTO_INCREMENT PRIMARY KEY, `action_date` DATE NOT NULL,
    `category` VARCHAR(32) NOT NULL, `title` VARCHAR(300) NOT NULL,
    `status` VARCHAR(20) NOT NULL DEFAULT 'planned', `result_note` TEXT,
    `business_experiment_id` INT NULL, `business_checkin_id` INT NULL,
    `created_at` DATETIME NOT NULL, `updated_at` DATETIME NOT NULL,
    UNIQUE KEY `uq_life_action_date_category` (`action_date`, `category`),
    INDEX `idx_life_action_date` (`action_date`),
    FOREIGN KEY (`business_experiment_id`) REFERENCES `business_experiments`(`id`) ON DELETE SET NULL,
    FOREIGN KEY (`business_checkin_id`) REFERENCES `business_checkins`(`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 私人行动教练（旧版每日晚间回顾，保留不再使用）
CREATE TABLE IF NOT EXISTS `daily_reviews` (
    `id` INT AUTO_INCREMENT PRIMARY KEY, `review_date` DATE NOT NULL,
    `location_scope` VARCHAR(30) NOT NULL, `low_stimulation_bucket` VARCHAR(20) NOT NULL,
    `day_note` TEXT, `completed_at` DATETIME NOT NULL, `created_at` DATETIME NOT NULL,
    `updated_at` DATETIME NOT NULL,
    UNIQUE KEY `uq_daily_review_date` (`review_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 由 iPhone 快捷指令主动同步的选定日历事件
CREATE TABLE IF NOT EXISTS `calendar_observations` (
    `id` INT AUTO_INCREMENT PRIMARY KEY, `source_event_id` VARCHAR(255) NOT NULL,
    `event_date` DATE NOT NULL, `starts_at` VARCHAR(40) NULL, `ends_at` VARCHAR(40) NULL,
    `category` VARCHAR(32) NULL, `title` VARCHAR(300) NULL, `received_at` DATETIME NOT NULL,
    `updated_at` DATETIME NOT NULL, `acknowledged_at` DATETIME NULL COMMENT '已确认为完成的标记',
    UNIQUE KEY `uq_calendar_source_event` (`source_event_id`),
    INDEX `idx_calendar_event_date` (`event_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 行动教练：自定义周期目标（同一时间只保留一个 active）
CREATE TABLE IF NOT EXISTS `life_periods` (
    `id` INT AUTO_INCREMENT PRIMARY KEY, `start_date` DATE NOT NULL, `end_date` DATE NOT NULL,
    `world_target` INT NOT NULL DEFAULT 0, `relationship_target` INT NOT NULL DEFAULT 0,
    `business_external_target` INT NOT NULL DEFAULT 0, `status` VARCHAR(20) NOT NULL DEFAULT 'active',
    `note` TEXT, `created_at` DATETIME NOT NULL, `updated_at` DATETIME NOT NULL,
    INDEX `idx_life_period_status` (`status`),
    INDEX `idx_life_period_dates` (`start_date`, `end_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 行动教练：不定时验收记录（一条即一次完成）
CREATE TABLE IF NOT EXISTS `life_action_records` (
    `id` INT AUTO_INCREMENT PRIMARY KEY, `period_id` INT NOT NULL,
    `category` VARCHAR(32) NOT NULL, `title` VARCHAR(300) NOT NULL,
    `source` VARCHAR(20) NOT NULL DEFAULT 'manual' COMMENT 'manual-手写, calendar-来自日历',
    `calendar_observation_id` INT NULL, `note` TEXT, `business_checkin_id` INT NULL,
    `completed_at` DATETIME NOT NULL, `created_at` DATETIME NOT NULL,
    FOREIGN KEY (`period_id`) REFERENCES `life_periods`(`id`) ON DELETE CASCADE,
    INDEX `idx_life_record_period` (`period_id`),
    INDEX `idx_life_record_category` (`category`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
