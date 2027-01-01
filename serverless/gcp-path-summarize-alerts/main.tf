terraform {
  required_version = ">= 1.7.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.50"
    }
  }
}

provider "google" {
  add_terraform_attribution_label = false
  project                         = var.project_id
  region                          = var.region
}

locals {
  api_name    = "summarize-all-${var.environment}"
  worker_name = "summarize-worker-${var.environment}"
  queue_name  = "${var.environment}-${var.pro_queue_id}"
  image       = "${var.region}-docker.pkg.dev/${var.project_id}/gcf-artifacts/summarize-all:${var.image_tag}"
  common_env = {
    ENVIRONMENT                  = var.environment
    PROJECT_ID                   = var.project_id
    LOCATION                     = var.region
    VERTEX_LOCATION              = "global"
    LITELLM_LOCAL_MODEL_COST_MAP = "True"
  }
}

resource "google_project_service" "apis" {
  for_each           = toset(var.required_apis)
  project            = var.project_id
  service            = each.key
  disable_on_destroy = false
}

resource "google_cloud_tasks_queue" "pro_queue" {
  name     = local.queue_name
  location = var.region
  rate_limits {
    max_concurrent_dispatches = 2
    max_dispatches_per_second = 1
  }
  retry_config {
    max_attempts  = 3
    max_backoff   = "3600s"
    min_backoff   = "15s"
    max_doublings = 16
  }
  depends_on = [google_project_service.apis]
}

module "worker" {
  source     = "./modules/service"
  name       = local.worker_name
  region     = var.region
  identity   = google_service_account.path["worker"].email
  image      = local.image
  env        = merge(local.common_env, { SERVICE_ROLE = "worker" })
  openai     = { secret = var.openai_api_key_secret, version = var.openai_secret_version }
  depends_on = [google_secret_manager_secret_iam_member.openai_accessor, google_project_iam_member.runtime]
}

module "api" {
  source   = "./modules/service"
  name     = local.api_name
  region   = var.region
  identity = google_service_account.path["api"].email
  image    = local.image
  env = merge(local.common_env, {
    SERVICE_ROLE      = "api"
    PRO_WORKER_URL    = "${module.worker.uri}/pro-worker"
    PRO_QUEUE_ID      = google_cloud_tasks_queue.pro_queue.name
    TASK_CALLER_EMAIL = google_service_account.path["caller"].email
  })
  depends_on = [google_cloud_run_v2_service_iam_member.worker_invoker, google_cloud_tasks_queue_iam_member.enqueue, google_service_account_iam_member.act_as]
}
