# Used only for initial adoption of the deployment created with gcloud.
locals {
  prefix = "projects/${var.project_id}/locations/${var.region}"
  emails = { for k, v in local.accounts : k => "${v}@${var.project_id}.iam.gserviceaccount.com" }
}

import {
  for_each = toset(var.required_apis)
  to       = google_project_service.apis[each.key]
  id       = "${var.project_id}/${each.key}"
}
import {
  for_each = local.accounts
  to       = google_service_account.path[each.key]
  id       = "projects/${var.project_id}/serviceAccounts/${local.emails[each.key]}"
}
import {
  for_each = local.runtime_roles
  to       = google_project_iam_member.runtime[each.key]
  id       = "${var.project_id} ${each.value.role} serviceAccount:${local.emails[each.value.account]}"
}
import {
  to = google_cloud_tasks_queue.pro_queue
  id = "${local.prefix}/queues/${local.queue_name}"
}
import {
  to = google_cloud_tasks_queue_iam_member.enqueue
  id = "${local.prefix}/queues/${local.queue_name} roles/cloudtasks.enqueuer serviceAccount:${local.emails.api}"
}
import {
  to = google_service_account_iam_member.act_as
  id = "projects/${var.project_id}/serviceAccounts/${local.emails.caller} roles/iam.serviceAccountUser serviceAccount:${local.emails.api}"
}
import {
  to = google_secret_manager_secret_iam_member.openai_accessor
  id = "projects/${var.project_id}/secrets/${var.openai_api_key_secret} roles/secretmanager.secretAccessor serviceAccount:${local.emails.worker}"
}
import {
  to = module.worker.google_cloud_run_v2_service.this
  id = "${local.prefix}/services/${local.worker_name}"
}
import {
  to = module.api.google_cloud_run_v2_service.this
  id = "${local.prefix}/services/${local.api_name}"
}
import {
  to = google_cloud_run_v2_service_iam_member.worker_invoker
  id = "${local.prefix}/services/${local.worker_name} roles/run.invoker serviceAccount:${local.emails.caller}"
}
import {
  to = google_cloud_run_v2_service_iam_member.app_invoker
  id = "${local.prefix}/services/${local.api_name} roles/run.invoker allUsers"
}
