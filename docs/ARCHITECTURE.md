# CivicGeo AI — Architecture & Design Diagrams

All diagrams are Mermaid, so you can edit them in VS Code (Mermaid preview extension), GitHub or https://mermaid.live.

## 1. System architecture

```mermaid
flowchart TB
  subgraph Client["React + TypeScript (Vite, Tailwind, Leaflet, Recharts)"]
    C1[Citizen portal]:::ui
    C2[Officer dashboard]:::ui
    C3[Admin portal]:::ui
  end
  N[Nginx<br/>static files + /api reverse proxy + security headers]
  subgraph API["FastAPI backend"]
    A1[Auth / RBAC<br/>JWT + bcrypt + rate limit]
    A2[Complaint intake<br/>image validation, EXIF strip]
    subgraph AI["AI layer"]
      M1[Image classifier<br/>ONNX Runtime]
      M2[NLP classifier<br/>TF-IDF + calibrated LR<br/>cause-vs-consequence]
      M3[Multimodal decision engine]
    end
    G1[GIS service<br/>ST_Contains / ST_DWithin]
    R1[Routing engine<br/>rules + jurisdictions + road ownership]
    P1[Priority engine<br/>explainable rules]
    D1[Duplicate detector<br/>distance + pHash + text]
    W1[Officer / admin workflows<br/>status lifecycle, audit]
  end
  DB[(PostgreSQL + PostGIS)]
  FS[(Image store<br/>uploads volume)]
  T["Training pipeline (Colab GPU)<br/>PyTorch → ONNX"]
  C1 & C2 & C3 --> N --> A1
  A1 --> A2 --> M1 & M2 --> M3 --> G1 --> R1 --> P1 --> DB
  A2 --> D1 --> DB
  A2 --> FS
  W1 --> DB
  T -. "image_classifier.onnx + .json" .-> M1
  classDef ui fill:#eefbf7,stroke:#11695c
```

## 2. Complaint processing pipeline

```mermaid
flowchart LR
  U[Photo + description + GPS] --> V{Valid image?<br/>type, size, decode}
  V -- no --> X1[400/415 error]
  V -- yes --> IMG[Image model] & TXT[Text model]
  IMG --> F{Decision engine}
  TXT --> F
  F -- reject --> X2[Ask for a relevant photo<br/>nothing stored]
  F -- review / clarify --> Q[Admin review queue]
  F -- auto --> L{Location<br/>in a configured city core?}
  L -- no / edge / city mismatch --> Q
  L -- yes --> RR{Routing rule}
  RR -- needs road owner --> RO{Road layer hit<br/>within 30 m?}
  RO -- no --> Q
  RO -- yes --> AS[Assign to owner dept]
  RR -- needs corporation --> CO{Verified corporation<br/>polygon contains point?}
  CO -- no --> Q
  CO -- yes --> AS
  RR -- direct, verified --> AS
  RR -- unverified --> Q
  AS --> PR[Priority + duplicates] --> OD[Officer dashboard + notifications]
  Q --> AD[Admin confirms category / department] --> OD
```

## 3. Data flow diagram — Level 0 (context)

```mermaid
flowchart LR
  Citizen((Citizen)) -- complaint, photo, location, feedback --> S[CivicGeo AI]
  S -- tracking ID, status, notifications --> Citizen
  Officer((Department officer)) -- status updates, resolution evidence --> S
  S -- assigned complaints, statistics --> Officer
  Admin((Administrator)) -- corrections, departments, jurisdictions --> S
  S -- review queue, analytics, audit, exports --> Admin
  OSM[(OpenStreetMap / Nominatim)] -- tiles, geocoding, facilities --> S
```

## 4. Data flow diagram — Level 1

```mermaid
flowchart TB
  E1((Citizen)) --> P1[1.0 Authenticate] --> D1[(Users)]
  E1 --> P2[2.0 Submit complaint] --> D2[(Complaints, Images)]
  P2 --> P3[3.0 Classify image + text] --> D3[(AI predictions)]
  P3 --> P4[4.0 Locate + route] --> D4[(Jurisdictions, Rules, Roads)]
  P4 --> D5[(Routing decisions, Assignments)]
  P4 --> P5[5.0 Prioritise + duplicates] --> D2
  E2((Officer)) --> P6[6.0 Update / resolve] --> D6[(Status history, Evidence)]
  P6 --> P7[7.0 Notify] --> D7[(Notifications)] --> E1
  E3((Admin)) --> P8[8.0 Review / reassign / configure] --> D5 & D4
  P8 --> D8[(Training corrections, Audit log)]
```

## 5. Use case diagram

```mermaid
flowchart LR
  Citizen((Citizen))
  Officer((Officer))
  Admin((Admin))
  subgraph CivicGeo AI
    U1([Register / login]); U2([Report issue with photo]); U3([Preview AI analysis]); U4([Pick location on map])
    U5([Track complaint]); U6([Give feedback / reopen]); U7([View department queue]); U8([Update status])
    U9([Resolve with after-photo]); U10([Review uncertain complaints]); U11([Correct category / reassign])
    U12([Manage departments, rules, boundaries]); U13([Manage users / officers]); U14([Analytics, heatmap, export]); U15([Audit log, model info])
  end
  Citizen --- U1 & U2 & U3 & U4 & U5 & U6
  Officer --- U1 & U7 & U8 & U9
  Admin --- U1 & U10 & U11 & U12 & U13 & U14 & U15
```

## 6. Sequence — automatic routing

```mermaid
sequenceDiagram
  actor C as Citizen
  participant FE as React app
  participant API as FastAPI
  participant IM as Image model (ONNX)
  participant NL as NLP model
  participant DE as Decision engine
  participant GIS as PostGIS
  participant DB as PostgreSQL
  actor O as Officer
  C->>FE: photo, description, map pin
  FE->>API: POST /api/complaints (multipart, JWT)
  API->>API: validate + re-encode image (EXIF stripped)
  API->>IM: pixels
  IM-->>API: class probabilities (temperature-scaled)
  API->>NL: description
  NL-->>API: category (cause clause weighted)
  API->>DE: image + text results
  DE-->>API: auto / review / clarify / reject + reason
  API->>GIS: ST_Contains(city core, corporation), ST_DWithin(road)
  GIS-->>API: city, zone, road owner
  API->>DB: complaint, predictions, routing decision, assignment, history
  API-->>FE: tracking ID + analysis + routing reason
  DB-->>O: appears in department queue + notification
  O->>API: acknowledge → in progress → resolve (after-photo)
  API->>DB: status history, evidence, citizen notification
  C->>API: feedback (closes) or reopen
```

## 7. Entity–relationship diagram

```mermaid
erDiagram
  ROLES ||--o{ USERS : has
  USERS ||--o| DEPARTMENT_OFFICERS : "is (officer)"
  DEPARTMENTS ||--o{ DEPARTMENT_OFFICERS : employs
  DEPARTMENTS ||--o{ ROUTING_RULES : "target of"
  JURISDICTIONS ||--o{ ROUTING_RULES : "scopes"
  DEPARTMENTS ||--o{ ROAD_SEGMENTS : owns
  USERS ||--o{ COMPLAINTS : files
  DEPARTMENTS ||--o{ COMPLAINTS : "currently handles"
  COMPLAINTS ||--o{ COMPLAINT_IMAGES : has
  COMPLAINTS ||--o{ AI_PREDICTIONS : has
  COMPLAINTS ||--o{ ROUTING_DECISIONS : has
  COMPLAINTS ||--o{ COMPLAINT_ASSIGNMENTS : has
  DEPARTMENTS ||--o{ COMPLAINT_ASSIGNMENTS : receives
  COMPLAINTS ||--o{ COMPLAINT_STATUS_HISTORY : has
  COMPLAINTS ||--o{ RESOLUTION_EVIDENCE : has
  COMPLAINT_IMAGES ||--o| RESOLUTION_EVIDENCE : "after photo"
  COMPLAINTS ||--o| FEEDBACK : receives
  COMPLAINTS ||--o{ NOTIFICATIONS : triggers
  USERS ||--o{ NOTIFICATIONS : receives
  COMPLAINTS ||--o{ TRAINING_CORRECTIONS : "corrected in"
  COMPLAINTS |o--o{ COMPLAINTS : "duplicate of"
  USERS ||--o{ AUDIT_LOGS : performs

  USERS {
    int id PK
    string email UK
    string password_hash
    int role_id FK
    bool is_active
  }
  DEPARTMENTS {
    int id PK
    string code UK
    string name
    string authority
    string city
    bool verified
    string source_url
  }
  JURISDICTIONS {
    int id PK
    string name
    string level
    string city
    text boundary_geojson
    geometry geom
    bool boundary_verified
  }
  ROUTING_RULES {
    int id PK
    string city
    string category
    int jurisdiction_id FK
    int department_id FK
    string requires_level
    bool requires_road_owner
    bool verified
  }
  ROAD_SEGMENTS {
    int id PK
    string name
    string owner_type
    int owner_department_id FK
    geometry geom
  }
  COMPLAINTS {
    int id PK
    string tracking_id UK
    int citizen_id FK
    string category
    float latitude
    float longitude
    geometry geom
    string status
    string priority
    float priority_score
    int department_id FK
    int duplicate_of_id FK
    bool needs_review
  }
  AI_PREDICTIONS {
    int id PK
    int complaint_id FK
    string source
    string category
    float confidence
    json probabilities
    string model_version
    string status
  }
  ROUTING_DECISIONS {
    int id PK
    int complaint_id FK
    string outcome
    int department_id FK
    text reason
    json evidence
  }
  COMPLAINT_STATUS_HISTORY {
    int id PK
    int complaint_id FK
    string from_status
    string to_status
    int actor_user_id FK
    text remark
  }
  AUDIT_LOGS {
    int id PK
    int user_id FK
    string action
    string entity
    int entity_id
    json details
    string ip
  }
```

**Relationship notes**

- A user has exactly one role. An officer user is linked to exactly one department through `department_officers`. Row-level access for officers is enforced by `complaints.department_id = officer.department_id`.
- `routing_rules` with `jurisdiction_id = NULL` are city-wide base rules. Rules with a jurisdiction (for example a city corporation polygon) override the base rule when the point lies inside that polygon.
- `complaint_assignments` keeps the full assignment history (`is_current` marks the live one). `complaints.department_id` is a denormalised pointer to it, which makes queue queries fast.
- `ai_predictions` stores the image, text, fused and admin rows separately, so the dashboard can explain every decision.
- `training_corrections` are admin category corrections. They count as candidate training data only after verification.
- On PostgreSQL, migration `0002` adds generated `geom` columns with GiST indexes on `jurisdictions`, `road_segments` and `complaints`.

## 8. Complaint status lifecycle

```mermaid
stateDiagram-v2
  [*] --> submitted
  submitted --> assigned: auto-routed
  submitted --> under_review: uncertain AI / jurisdiction
  under_review --> assigned: admin confirms
  under_review --> rejected: admin rejects
  assigned --> acknowledged: officer
  acknowledged --> in_progress: officer
  in_progress --> resolved: officer + remarks (+ after photo)
  resolved --> closed: citizen feedback
  resolved --> reopened: citizen
  reopened --> acknowledged
  reopened --> in_progress
  closed --> [*]
```
