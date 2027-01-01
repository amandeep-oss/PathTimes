terraform {
  required_providers {
    google = { source = "hashicorp/google" }
  }
}

variable "name" { type = string }
variable "region" { type = string }
variable "identity" { type = string }
variable "image" { type = string }
variable "env" { type = map(string) }
variable "openai" {
  type    = object({ secret = string, version = string })
  default = null
}

resource "google_cloud_run_v2_service" "this" {
  name                = var.name
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  deletion_protection = true

  # Cloud Run tracks the last deployment tool independently of service settings.
  lifecycle {
    ignore_changes = [client, client_version]
  }

  scaling {
    min_instance_count = 0
  }

  template {
    service_account                  = var.identity
    timeout                          = "240s"
    max_instance_request_concurrency = 4
    scaling { max_instance_count = 2 }
    containers {
      image = var.image
      ports { container_port = 8080 }
      resources {
        limits            = { cpu = "1", memory = "1Gi" }
        cpu_idle          = true
        startup_cpu_boost = true
      }
      dynamic "env" {
        for_each = var.env
        content {
          name  = env.key
          value = env.value
        }
      }
      dynamic "env" {
        for_each = var.openai[*]
        content {
          name = "OPENAI_API_KEY"
          value_source {
            secret_key_ref {
              secret  = env.value.secret
              version = env.value.version
            }
          }
        }
      }
    }
  }
  traffic {
    type    = "TRAFFIC_TARGET_ALLOCATION_TYPE_LATEST"
    percent = 100
  }
}
output "uri" { value = google_cloud_run_v2_service.this.uri }
output "name" { value = google_cloud_run_v2_service.this.name }
