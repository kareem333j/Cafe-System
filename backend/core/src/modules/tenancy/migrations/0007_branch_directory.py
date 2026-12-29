from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("tenancy", "0006_branch_receipt_logo_branch_receipt_template_and_more"),
        ("identity", "0012_counter_permissions"),
    ]
    operations = [
        migrations.RunSQL(
            """
    CREATE POLICY branch_directory ON tenancy_branch FOR SELECT USING (
        id = ANY (COALESCE(NULLIF(current_setting('cafe.directory_ids', true), ''), '{}')::uuid[])
        AND (
            EXISTS (SELECT 1 FROM identity_branchaccess a
              WHERE a.user_id = NULLIF(current_setting('cafe.directory_staff', true), '')::bigint
              AND a.tenant_id = tenancy_branch.tenant_id AND a.branch_id = tenancy_branch.id
              AND a.active AND a.can_read AND NOT a.archived)
            OR EXISTS (SELECT 1 FROM identity_managementgrant g
              WHERE g.user_id = NULLIF(current_setting('cafe.directory_manager', true), '')::bigint
              AND g.tenant_id = tenancy_branch.tenant_id AND g.branch_id = tenancy_branch.id AND g.active)
        )
    );
    """,
            "DROP POLICY branch_directory ON tenancy_branch;",
        )
    ]
