locals {
  accounts = { for id in ["api", "worker", "caller"] : id => "path-${var.environment}-${id}" }
  runtime_roles = {
    for pair in setproduct(["api", "worker"], ["roles/datastore.user", "roles/aiplatform.user"]) :
    "${pair[0]}-${basename(pair[1])}" => { account = pair[0], role = pair[1] }
  }
}

resource "google_service_account" "path" {
  for_each     = local.accounts
  account_id   = each.value
  display_name = each.value
  depends_on   = [google_project_service.apis]
}

resource "google_project_iam_member" "runtime" {
  for_each = local.runtime_roles
  project  = var.project_id
  role     = each.value.role
  member   = google_service_account.path[each.value.account].member
}

resource "google_secret_manager_secret_iam_member" "openai_accessor" {
  secret_id = var.openai_api_key_secret
  role      = "roles/secretmanager.secretAccessor"
  member    = google_service_account.path["worker"].member
}

resource "google_cloud_tasks_queue_iam_member" "enqueue" {
  name     = google_cloud_tasks_queue.pro_queue.name
  location = var.region
  role     = "roles/cloudtasks.enqueuer"
  member   = google_service_account.path["api"].member
}

resource "google_service_account_iam_member" "act_as" {
  service_account_id = google_service_account.path["caller"].name
  role               = "roles/iam.serviceAccountUser"
  member             = google_service_account.path["api"].member
}

resource "google_cloud_run_v2_service_iam_member" "worker_invoker" {
  name     = module.worker.name
  location = var.region
  role     = "roles/run.invoker"
  member   = google_service_account.path["caller"].member
}

resource "google_cloud_run_v2_service_iam_member" "app_invoker" {
  name     = module.api.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "allUsers"
}
