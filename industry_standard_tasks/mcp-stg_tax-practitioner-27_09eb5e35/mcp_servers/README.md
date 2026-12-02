# MCP projects

The eight original app projects expose 404 tools in their original `tasks` profiles:
QuickBooks (75), TaxJar (24), Excel (90), WhatsApp (39), Zoom (35), Word (75),
Acrobat (26), and Outlook (40).

`filesystem` supplies five file-authoring tools corresponding to the original
performer's Python workspace. `tp27_evidence` supplies four read-only grading tools;
it is declared only in `grader_mcp_servers`. Each task therefore enables the eight
app servers plus filesystem, while the world supports all ten projects.

Each project contains its source, bounded public-PyPI dependencies, README and
matching registration JSON. Commands run from the project root; deployment working
directories and external URLs are supplied by the STG integrator, not pinned here.
Python 3.13 is selected explicitly. The Word setup installs the public system
libraries needed by its original PDF export implementation when absent.
