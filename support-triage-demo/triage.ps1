param(
    [Parameter(Mandatory = $true)]
    [string]$TicketFile
)

Write-Host "==================================================" -ForegroundColor Cyan
Write-Host " PROJECT 2: SUPPORT TICKET TRIAGE & REFUND CHECK" -ForegroundColor Cyan
Write-Host " Ticket: $TicketFile" -ForegroundColor Cyan
Write-Host "==================================================" -ForegroundColor Cyan

# Read the raw customer email
$ticketText = Get-Content $TicketFile -Raw

# ---------------------------------------------------------
# STEP 1: AI CLASSIFIER (Claude Haiku, zero tools)
# Job: Turn messy email into 4 clean labels. NO refund decision!
# ---------------------------------------------------------
Write-Host "`n[STEP 1] Calling Claude Haiku (AI Classifier)..." -ForegroundColor Yellow
$schema = (Get-Content .\classify-schema.json -Raw) -replace '\s+',' ' -replace '"','\"'

$step1Raw = $ticketText | claude -p "Classify this support ticket." --model haiku --tools="" --output-format json --json-schema $schema
$step1 = ($step1Raw -join "`n") | ConvertFrom-Json
$triage = $step1.structured_output

Write-Host "  Intent   : $($triage.intent)"
Write-Host "  Urgency  : $($triage.urgency)"
Write-Host "  Order ID : $($triage.order_id)"
Write-Host "  Summary  : $($triage.summary)"
Write-Host ("  Step 1 Cost: `${0:N4}" -f $step1.total_cost_usd) -ForegroundColor DarkGray

# ---------------------------------------------------------
# STEP 2: DETERMINISTIC POLICY GATE (Pure Code, ZERO LLM!)
# Job: Check real order data & enforce exact money rules.
# ---------------------------------------------------------
Write-Host "`n[STEP 2] Running Deterministic Policy Gate (ZERO AI)..." -ForegroundColor Green
$orders = Get-Content .\orders.json -Raw | ConvertFrom-Json
$order = $orders | Where-Object { $_.order_id -eq $triage.order_id } | Select-Object -First 1

$decision = ""
$reason = ""

if ($triage.intent -ne "refund") {
    $decision = "ROUTE_TO_" + $triage.intent.ToUpper()
    $reason = "Non-refund ticket routed to the $($triage.intent) team."
}
elseif (-not $order) {
    $decision = "HUMAN_ESCALATE_ORDER_NOT_FOUND"
    $reason = "Order ID '$($triage.order_id)' was not found in orders.json."
}
elseif ($order.fraud_flag -eq $true) {
    $decision = "HUMAN_ESCALATE_FRAUD"
    $reason = "Account has an active fraud flag; manual review required."
}
elseif ($order.order_age_days -gt 30) {
    $decision = "REFUND_DENIED_PAST_30_DAYS"
    $reason = "Order $($order.order_id) is $($order.order_age_days) days old (policy limit is 30 days)."
}
elseif ($order.amount_usd -gt 100) {
    $decision = "HUMAN_ESCALATE_HIGH_VALUE"
    $reason = "Order $($order.order_id) is `$$($order.amount_usd) (over `$100 auto-refund limit)."
}
else {
    $decision = "AUTO_REFUND_APPROVED"
    $reason = "Order $($order.order_id) (`$$($order.amount_usd), $($order.order_age_days) days old) meets all refund rules."
}

Write-Host "  LOCKED DECISION : $decision" -ForegroundColor Magenta
Write-Host "  EXACT REASON    : $reason"

# ---------------------------------------------------------
# STEP 3: FOCUSED LANE DRAFT (Claude Haiku, zero tools)
# Job: Write a warm customer email obeying the LOCKED decision.
# ---------------------------------------------------------
Write-Host "`n[STEP 3] Calling Claude Haiku (Focused Reply Drafter)..." -ForegroundColor Yellow

$draftInput = @"
CUSTOMER EMAIL:
$ticketText

LOCKED POLICY DECISION (DO NOT CONTRADICT THIS):
Decision: $decision
Reason: $reason
"@

$draftPrompt = "Draft a polite, clear, 3-to-4 sentence customer support reply that strictly obeys the LOCKED POLICY DECISION. Never promise a refund if the decision is denied or escalated. Sign off as Acme Support."

$step3Raw = $draftInput | claude -p $draftPrompt --model haiku --tools="" --output-format json
$step3 = ($step3Raw -join "`n") | ConvertFrom-Json

Write-Host "`n--- FINAL CUSTOMER REPLY ---" -ForegroundColor Cyan
Write-Host $step3.result
Write-Host "----------------------------" -ForegroundColor Cyan

$totalCost = [double]$step1.total_cost_usd + [double]$step3.total_cost_usd
Write-Host ("`nTotal Workflow Cost (Step 1 + Step 3): `${0:N4} | Step 2 Code Cost: `$0.0000" -f $totalCost) -ForegroundColor Green
