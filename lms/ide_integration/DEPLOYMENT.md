# Izensphere LMS – IDE Integration Deployment & Rollback Guide

## 1. Backend Installation & Database Migration
```bash
cd /apps/frappe-bench
bench --site izensphere.lms.com migrate
bench --site izensphere.lms.com clear-cache
```

## 2. Frontend Build
```bash
cd /apps/frappe-bench
bench build --app lms
bench restart
```

## 3. VS Code Connector (`izensphere-ide-connector`)
```bash
cd /apps/frappe-bench/apps/lms/izensphere-ide-connector
npm install
npm run compile
# Package as .vsix if distributing:
# npx @vscode/vsce package
```

## 4. Rollback Procedure (Non-Destructive)
1. Do **not** reset the production site or delete user/workspace data.
2. Check out the previous commit/branch in `/apps/frappe-bench/apps/lms`.
3. Run:
```bash
cd /apps/frappe-bench
bench --site izensphere.lms.com clear-cache
bench build --app lms
bench restart
```
