# These values are printed after `terraform apply`
# Copy them into your local.settings.json for local development

output "resource_group_name" {
  description = "Resource group name"
  value       = azurerm_resource_group.main.name
}

output "function_app_name" {
  description = "Azure Function App name — used in `func azure functionapp publish`"
  value       = azurerm_function_app_flex_consumption.main.name
}

output "function_app_url" {
  description = "Live URL of your deployed Function App"
  value       = "https://${azurerm_function_app_flex_consumption.main.default_hostname}/api/chat"
}

output "cosmos_db_account_name" {
  description = "Cosmos DB account name"
  value       = azurerm_cosmosdb_account.main.name
}

output "key_vault_name" {
  description = "Key Vault name"
  value       = azurerm_key_vault.main.name
}

output "key_vault_uri" {
  description = "Key Vault URI"
  value       = azurerm_key_vault.main.vault_uri
}

output "application_insights_connection_string" {
  description = "Application Insights connection string — put this in local.settings.json"
  value       = azurerm_application_insights.main.connection_string
  sensitive   = true
}

output "application_insights_instrumentation_key" {
  description = "Application Insights instrumentation key"
  value       = azurerm_application_insights.main.instrumentation_key
  sensitive   = true
}
