# IT Operations Dashboard

A single dashboard that gives an IT team a clear view of **help desk performance, device health, Active Directory security risks and onboarding/offboarding compliance**, and points out what needs fixing first.

![Overview tab: key numbers and the ranked list of issues that need attention](screenshots/dashboard-overview.png)

## Why I built this

IT teams already have the data: ticket exports, AD account details and device inventories. The problem is that it sits in separate tools, so issues like a former employee's account that still has group access, or a laptop still on Windows 10, get missed. This dashboard pulls those sources together and turns them into a short, ranked "Needs attention" list.

## Features

| Tab | What it shows | Questions it answers |
|---|---|---|
| **Overview** | Key numbers and a ranked "Needs attention" list with severity levels | What should IT work on today? |
| **Help desk** | Volume by category/department, resolution time, SLA compliance, open-ticket queue | Where do tickets come from? Are we meeting SLAs? What would a KB article fix? |
| **Devices** | OS versions, device age, low disk, devices not seen recently; CSV export | Which devices need upgrades? What goes in next year's refresh budget? |
| **Security audit** | Stale accounts, Domain Admins outside IT, passwords that never expire, disabled accounts with group access; downloadable audit report | Are we following least privilege? Is offboarding actually removing access? |
| **Account lifecycle** | Monthly account changes, offboarding completion rate, incomplete offboardings | Is every departure fully offboarded? |

Thresholds (stale account days, low-disk %, refresh age, supported OS versions) are constants at the top of `app.py` so they can match any organization's policy.

## Screenshots

| Help desk | Devices |
|---|---|
| ![Help desk tab](screenshots/dashboard-help-desk.png) | ![Devices tab](screenshots/dashboard-devices.png) |
| **Security audit** | **Account lifecycle** |
| ![Security audit tab](screenshots/dashboard-security-audit.png) | ![Account lifecycle tab](screenshots/dashboard-account-lifecycle.png) |

## Run it

```bash
pip install -r requirements.txt
python generate_sample_data.py     # creates realistic sample data in ./data
streamlit run app.py               # opens http://localhost:8501
```

## Use real data

The sample data is for a fictional 120-person organization. To use real data, replace the CSVs in `data/` with files that use the same columns. Example PowerShell exports:

**AD users** → `data/ad_users.csv`
```powershell
Get-ADUser -Filter * -Properties DisplayName,Department,Enabled,Created,LastLogonDate,PasswordLastSet,PasswordNeverExpires,MemberOf |
  Select SamAccountName,DisplayName,Department,Enabled,
         @{n='Created';e={$_.Created.ToString('yyyy-MM-dd')}},
         @{n='LastLogonDate';e={if($_.LastLogonDate){$_.LastLogonDate.ToString('yyyy-MM-dd')}}},
         @{n='PasswordLastSet';e={if($_.PasswordLastSet){$_.PasswordLastSet.ToString('yyyy-MM-dd')}}},
         PasswordNeverExpires,
         @{n='MemberOf';e={($_.MemberOf | ForEach-Object { ($_ -split ',')[0] -replace '^CN=' }) -join ';'}} |
  Export-Csv data\ad_users.csv -NoTypeInformation
```

**Device inventory** → `data/assets.csv` (run on each machine or remotely with `Invoke-Command`)
```powershell
$cs   = Get-CimInstance Win32_ComputerSystem
$bios = Get-CimInstance Win32_BIOS
$os   = Get-CimInstance Win32_OperatingSystem
$disk = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='C:'"
[pscustomobject]@{
  Hostname     = $env:COMPUTERNAME
  Manufacturer = $cs.Manufacturer
  Model        = $cs.Model
  SerialNumber = $bios.SerialNumber
  OS           = "$($os.Caption) $((Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').DisplayVersion)"
  RAM_GB       = [math]::Round($cs.TotalPhysicalMemory / 1GB)
  DiskTotal_GB = [math]::Round($disk.Size / 1GB)
  DiskFree_GB  = [math]::Round($disk.FreeSpace / 1GB, 1)
  LastSeen     = (Get-Date).ToString('yyyy-MM-dd')
}
```
(Add `AssetTag`, `Type`, `PurchaseDate`, `AssignedTo` and `Status` from your asset records.)

**Tickets** → `data/tickets.csv`: export from osTicket, GLPI or another ticketing system and rename the columns to match the list below.

### Column reference

| File | Columns |
|---|---|
| `tickets.csv` | TicketID, Opened, Closed, Status, Category, Priority, Department, AssignedTech, SLA_Hours |
| `assets.csv` | AssetTag, Hostname, Type, Manufacturer, Model, SerialNumber, OS, RAM_GB, DiskTotal_GB, DiskFree_GB, PurchaseDate, LastSeen, AssignedTo, Status |
| `ad_users.csv` | SamAccountName, DisplayName, Department, Enabled, Created, LastLogonDate, PasswordLastSet, PasswordNeverExpires, MemberOf (`;`-separated) |
| `account_changes.csv` | Date, Action (Onboard/Offboard), SamAccountName, Department, PerformedBy, GroupsRemoved (Yes/No) |

## Tech
Python, Streamlit, pandas, Plotly, PowerShell (data collection). Typeface: Public Sans (SIL Open Font License), bundled in `static/fonts`.

## Next steps
- Connect to Microsoft Graph to pull Microsoft 365 / Entra ID sign-in data directly
- Schedule the PowerShell exports to run nightly with Task Scheduler
- Email a weekly summary of new findings to the IT team
