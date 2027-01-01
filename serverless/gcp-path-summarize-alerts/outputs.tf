output "environment" {
  value = var.environment
}
output "function_url" { value = "${module.api.uri}/summarize" }
output "run_service_uri" { value = module.api.uri }
output "worker_url" { value = "${module.worker.uri}/pro-worker" }
output "cache_function_url" {
  description = "IAM-protected cache viewer"
  value       = "${module.worker.uri}/cache"
}
output "pro_queue" { value = google_cloud_tasks_queue.pro_queue.name }
