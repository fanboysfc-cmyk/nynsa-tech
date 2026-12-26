# **NYNSA TECH — Authentication & Access Workflow**

## **1. Overall system architecture**
**NYNSA TECH**

## **Choose your portal**
Admin Portal · Business Portal

**Admin**

Admin sign-in

**Admin verification**

**Admin dashboard**

**Business**

Business sign-in

**Business verification**

**Business dashboard**

**Supabase Auth**

Identity · Passwords · Sessions · Email verification · MFA

**FastAPI + Supabase PostgreSQL**

Authorisation · Memberships · Roles · Permissions · RLS · Entitlements

There is one central identity infrastructure, not two independent authentication systems.

# **2. First screen — portal selection**
[How to amend certification data access rights for the Supply Chain Portal - GLOBALG.A.P. Wiki Site](https://images.openai.com/static-rsc-4/J_A0qbREUoS3Lz2BpDUEVZmOITCp5xUoy39eA5Ht3jBgY1ZNWKkCVOwmv3pGBbX9tvfvwpXLoQp7KzRyzPz6UhcmoATlxkZKXQUUQye8q-t_mCcE1zUtFYL9oql0xsqIlDA3Mbq0P0eGuTMQwhLn1owIheq4FNhteEHxs7CrvcI?purpose=inline)[ggwiki-globalgap.org](https://ggwiki-globalgap.org/how-to-amend-certification-data-access-rights-for-the-supply-chain-portal/?utm_source=chatgpt.com)

The first page should contain:

- NYNSA TECH identity and logo.
- A clear welcome heading.
- Two prominent choices: Admin Portal and Business Portal.
- A short explanation under each.
- A help/support link.
**Design law: Hick's Law.** Two clear choices reduce decision complexity. Users should not be confronted with six different login options.

Selecting either choice takes the user to its respective sign-in page.

# **3. Admin authentication workflow**
[capterra.in](https://www.capterra.in/software/1095014/Tack-Tools-Pro?utm_source=chatgpt.com)

### **Step A — Admin enters credentials**
The form requests:

Field | Purpose

Email | Identifies the Supabase Auth account

Position | Identifies the expected NYNSA TECH position

Password | Authenticates the user

### **Step B — Supabase Auth verifies identity**
The frontend sends the email and password to Supabase Auth.

Supabase checks the credentials and returns a session if valid.

### **Step C — FastAPI verifies admin authority**
FastAPI:

1. Verifies the access token.
2. Retrieves the user's identity.
3. Checks the NYNSA TECH admin assignment.
4. Checks that the submitted position matches the assigned position.
5. Checks the account is active.
6. Retrieves the authorised dashboard destination and permissions.
The position field never grants administrative privileges by itself.

### **Step D — Route to the correct dashboard**

Assigned position | Dashboard

CEO | Executive dashboard

COO | Operations dashboard

CTO | Technology dashboard

CFO | Finance dashboard

Head of Marketing & Communications | Marketing dashboard

Each founder gets an individual account. No shared administrator credentials.

Admin MFA should be required, ideally using an authenticator-based factor.

# **4. Business authentication workflow**
[capterra.com](https://www.capterra.com/p/10032525/Tiemdo/?utm_source=chatgpt.com)

The business login form requests:

1. Unique Business ID.
2. Recognised Business Name.
3. Employee position.
4. Email address.
5. Username.
6. Password.

### **Step A — Identify the business**
The backend checks the supplied Business ID and business name against the registered business record.

For example:

Illustrative registered business
**Akosua Fashion House**

Business ID

**NYN-BIZ-000124**

Business status

**ACTIVE**

Product access

**RetailOS**

The ID and name must match the same approved tenant. An unknown or suspended business cannot proceed to its workspace.

### **Step B — Authenticate the employee**
Supabase Auth verifies the email and password.

The backend then checks:

- Is this user a member of this business?
- Is the membership active?
- Does the username belong to this membership?
- Does the submitted position match the assigned role?
- Is the business subscription and product entitlement valid?

### **Step C — Authorise and route**
Only after all checks succeed does FastAPI return the appropriate destination.

A user cannot change their submitted position from Accountant to Owner to gain more permissions.

# **5. Business owner-controlled employee invitations**
This is the most important part of the business onboarding system.

[Introducing the new Mono Dashboard](https://images.openai.com/static-rsc-4/KmQerkoqknYnH0ut_A3FtEoQLW6aPVdrP4-WvVsH3GW6OVepP2deRNpA3T4SKJLa2_1ceaIRjk6eP7Cl-MOYcXWsC9KF5OVk85pzuLjaXRRWyd7gRgXMVQll2STt5MkjVUv-J71saf2S8qjfsuN0qIRQ-sTFyjN5ArQ8H_vkGks?purpose=inline)[mono.co](https://mono.co/blog/introducing-new-mono-dashboard?utm_source=chatgpt.com)

### **The owner's journey**

1. **Owner signs in**

Supabase authenticates the owner. FastAPI verifies their owner membership and permissions.
2. **Owner opens Team Management**

The owner selects the business workspace and opens employee management.
3. **Owner invites an employee**

They enter the employee's name, email, username and assigned position.
4. **System creates an invitation**

The backend records the invitation against that business, with an expiration time and secure, single-use invitation token.
5. **Employee receives invitation**

They receive a link to the NYNSA TECH registration page.
6. **Employee creates an account**

They accept the invitation, verify their email and establish their password through Supabase Auth.
7. **Membership is activated**

The backend validates the invitation and creates the employee's business membership and assigned permissions.
8. **Employee can sign in**

Their account now has access only to the relevant business and authorised modules.

### **Invitation example**
**Invite team member**

Business

**Akosua Fashion House**

EMPLOYEE DETAILS

**Employee name:** Ama Mensah

**Email:** ama@example.com

**Username:** ama.accounts

**Assigned position:** Accountant

Invitation pending
Example only — no invitation has been sent.
The owner can revoke a pending invitation, deactivate a membership or change permissions within allowed boundaries.

An employee cannot invite themselves into another organisation.

**Important:** The invitation token should be hashed in the database, expire, be single-use and be bound to the intended email and business. The owner must not create or know an employee's password.

# **6. Supabase database structure**
These are the principal records that connect authentication to the business system.

Table | What it stores

`auth.users` | Supabase identities

`profiles` | Personal profile information

`platform_admins` | Authorised NYNSA TECH administrators and positions

`businesses` | Registered business records

`business_memberships` | Users belonging to businesses

`roles` | Owner, Manager, Receptionist, Accountant

`permissions` | Individual capabilities

`role_permissions` | Role-to-permission relationships

`business_invitations` | Invitations, expiry and acceptance status

`business_applications` | Business registration and approval

`product_entitlements` | Which products each business can use

`audit_logs` | Important security and administrative events

The relationship should look like this:

#chatgpt-mermaid-_r_21q_{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:16px;fill:rgb(237, 237, 237);}@keyframes edge-animation-frame{from{stroke-dashoffset:0;}}@keyframes dash{to{stroke-dashoffset:0;}}#chatgpt-mermaid-_r_21q_ .edge-animation-slow{stroke-dasharray:9,5!important;stroke-dashoffset:900;animation:dash 50s linear infinite;stroke-linecap:round;}#chatgpt-mermaid-_r_21q_ .edge-animation-fast{stroke-dasharray:9,5!important;stroke-dashoffset:900;animation:dash 20s linear infinite;stroke-linecap:round;}#chatgpt-mermaid-_r_21q_ .error-icon{fill:rgb(48, 48, 48);}#chatgpt-mermaid-_r_21q_ .error-text{fill:rgb(237, 237, 237);stroke:rgb(237, 237, 237);}#chatgpt-mermaid-_r_21q_ .edge-thickness-normal{stroke-width:1px;}#chatgpt-mermaid-_r_21q_ .edge-thickness-thick{stroke-width:3.5px;}#chatgpt-mermaid-_r_21q_ .edge-pattern-solid{stroke-dasharray:0;}#chatgpt-mermaid-_r_21q_ .edge-thickness-invisible{stroke-width:0;fill:none;}#chatgpt-mermaid-_r_21q_ .edge-pattern-dashed{stroke-dasharray:3;}#chatgpt-mermaid-_r_21q_ .edge-pattern-dotted{stroke-dasharray:2;}#chatgpt-mermaid-_r_21q_ .marker{fill:rgb(175, 175, 175);stroke:rgb(175, 175, 175);}#chatgpt-mermaid-_r_21q_ .marker.cross{stroke:rgb(175, 175, 175);}#chatgpt-mermaid-_r_21q_ svg{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:16px;}#chatgpt-mermaid-_r_21q_ p{margin:0;}#chatgpt-mermaid-_r_21q_ .entityBox{fill:rgb(9, 23, 44);stroke:rgb(31, 78, 148);}#chatgpt-mermaid-_r_21q_ .relationshipLabelBox{fill:rgb(48, 48, 48);opacity:0.7;background-color:rgb(48, 48, 48);}#chatgpt-mermaid-_r_21q_ .relationshipLabelBox rect{opacity:0.5;}#chatgpt-mermaid-_r_21q_ .labelBkg{background-color:rgba(48, 48, 48, 0.5);}#chatgpt-mermaid-_r_21q_ .edgeLabel{background-color:rgb(0, 0, 0);}#chatgpt-mermaid-_r_21q_ .edgeLabel .label rect{fill:rgb(0, 0, 0);}#chatgpt-mermaid-_r_21q_ .edgeLabel .label text{fill:rgb(237, 237, 237);}#chatgpt-mermaid-_r_21q_ .edgeLabel .label{fill:rgb(31, 78, 148);font-size:14px;}#chatgpt-mermaid-_r_21q_ .label{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";color:rgb(237, 237, 237);}#chatgpt-mermaid-_r_21q_ .edge-pattern-dashed{stroke-dasharray:8,8;}#chatgpt-mermaid-_r_21q_ .node rect,#chatgpt-mermaid-_r_21q_ .node circle,#chatgpt-mermaid-_r_21q_ .node ellipse,#chatgpt-mermaid-_r_21q_ .node polygon{fill:rgb(9, 23, 44);stroke:rgb(31, 78, 148);stroke-width:1px;}#chatgpt-mermaid-_r_21q_ .relationshipLine{stroke:rgb(175, 175, 175);stroke-width:1px;fill:none;}#chatgpt-mermaid-_r_21q_ .marker{fill:none!important;stroke:rgb(175, 175, 175)!important;stroke-width:1;}#chatgpt-mermaid-_r_21q_ [data-look=neo].labelBkg{background-color:rgba(48, 48, 48, 0.5);}#chatgpt-mermaid-_r_21q_ .node .neo-node{stroke:rgb(31, 78, 148);}#chatgpt-mermaid-_r_21q_ [data-look="neo"].node rect,#chatgpt-mermaid-_r_21q_ [data-look="neo"].cluster rect,#chatgpt-mermaid-_r_21q_ [data-look="neo"].node polygon{stroke:url(#chatgpt-mermaid-_r_21q_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-_r_21q_ [data-look="neo"].swimlane.cluster rect{filter:none;}#chatgpt-mermaid-_r_21q_ [data-look="neo"].node path{stroke:url(#chatgpt-mermaid-_r_21q_-gradient);stroke-width:1px;}#chatgpt-mermaid-_r_21q_ [data-look="neo"].node .outer-path{filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-_r_21q_ [data-look="neo"].node .neo-line path{stroke:rgb(31, 78, 148);filter:none;}#chatgpt-mermaid-_r_21q_ [data-look="neo"].node circle{stroke:url(#chatgpt-mermaid-_r_21q_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-_r_21q_ [data-look="neo"].node circle .state-start{fill:#000000;}#chatgpt-mermaid-_r_21q_ [data-look="neo"].icon-shape .icon{fill:url(#chatgpt-mermaid-_r_21q_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-_r_21q_ [data-look="neo"].icon-shape .icon-neo path{stroke:url(#chatgpt-mermaid-_r_21q_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-_r_21q_ :root{--mermaid-font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";}AUTH_USERSPROFILESBUSINESS_MEMBERSHIPSBUSINESSESBUSINESS_INVITATIONSPLATFORM_ADMINSROLESROLE_PERMISSIONSPERMISSIONSPRODUCT_ENTITLEMENTShasjoinscontainsissuesmay_beassignsgrantsdefinesowns

A user can have multiple memberships, each with its own role. This is essential for future growth.

# **7. Routing to the correct dashboards**
The backend should return a validated destination, not allow the browser to invent one.

Account | Example destination

NYNSA CEO | `/admin/executive`

NYNSA CTO | `/admin/technology`

Business Owner | `/business/overview`

Business Manager | `/business/operations`

Receptionist | `/business/pos`

Accountant | `/business/finance`

These routes are navigation destinations, not security controls. Every API operation still checks permissions independently.

If a user belongs to multiple businesses, the system should show a workspace selector before opening the relevant dashboard.

# **8. Design laws applied across the experience**

Principle | Implementation

Hick's Law | Two portal choices on the first screen

Fitts's Law | Clear, sufficiently large buttons and controls

Jakob's Law | Familiar authentication conventions

Miller's Law | Group business and employee details logically

Von Restorff | Distinct portal identity without excessive colour

Doherty Threshold | Fast validation feedback and visible progress

Consistency | Shared typography, spacing and interaction rules

Accessibility | Keyboard support, contrast, labels and error announcements

Peak-End Rule | Clear success state and useful dashboard arrival

The visual system should follow your December design standard: intentional hierarchy, purposeful green, charcoal and warm-white foundations, real content, meaningful empty states, and restrained motion. No generic AI-generated dashboard styling.

# **9. Authentication failure and recovery states**
These must be designed before release, not added as an afterthought.

Situation | Expected response

Incorrect password | Generic sign-in error

Unverified email | Verification prompt

Unknown Business ID | Business could not be verified

Wrong business name | Business identification mismatch

Employee not invited | Contact your business owner

Expired invitation | Invitation expired; request a new one

Revoked membership | Access no longer authorised

Suspended business | Business access currently suspended

Expired session | Securely sign in again

Insufficient permissions | Access denied with an appropriate explanation

Avoid revealing whether an email address exists during unauthenticated recovery or sign-in attempts.

# **10. The full implementation and testing sequence**
These are implementation workstreams, not permission to stop after each one. The goal is a complete, locally implemented and tested system.

Workstream | Completion criteria

Portal UI | Admin/Business selection and responsive forms

Supabase Auth | Real registration, login, logout, refresh and recovery

Admin verification | Position-bound admin accounts and MFA

Business identification | Business ID and recognised-name validation

Invitations | Owner-controlled, expiring, single-use invitations

Memberships | Correct employee-to-business relationships

Authorisation | Backend and database permission enforcement

RLS | Cross-tenant isolation tests

Routing | Correct dashboard for every assigned role

Session UX | Loading, errors, expired sessions and logout

Integration | RetailOS and other modules respect product entitlements

## **11. Critical end-to-end security tests**
Before calling this complete, we must prove:

1. An unauthorised user cannot enter the Admin Portal.
2. A business employee cannot register themselves without an invitation.
3. An employee from Business A cannot access Business B's data.
4. An Accountant cannot gain Owner permissions by changing the form.
5. A revoked invitation cannot be reused.
6. A suspended membership loses protected access.
7. A user with multiple businesses receives the correct permissions after switching.
8. A logged-out user cannot continue accessing protected endpoints with an expired or revoked session.

## **Final architectural decision**
Proposed system specification
**One central identity system. Two portal experiences. Multiple authorised workspaces.**

- Supabase Auth: identities and sessions.
- PostgreSQL: businesses, memberships, roles and permissions.
- FastAPI: authentication verification, authorisation and routing decisions.
- RLS: database-level tenant isolation.
- Frontend: portal selection, login, invitation acceptance and dashboard experiences.
- Business Owners: control employee invitations.
- NYNSA TECH Admins: control platform administrators, business approval and product access.