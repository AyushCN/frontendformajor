// Package db is the Postgres access layer. It defines GORM models that mirror
// the SQL schema applied by the numbered migrations in backend/migrations/,
// plus every query the rest of the backend needs. Schema changes always go
// through new migration files first; the models here must be kept in sync.
package db

import (
	"time"

	"gorm.io/datatypes"
)

// ---- Typed status constants ---------------------------------------------
// No magic strings: every status value in the codebase flows through one of
// these typed constants so the compiler catches typos.

// SandboxStatus describes the lifecycle of a sandbox.
type SandboxStatus string

const (
	StatusQueued     SandboxStatus = "queued"     // accepted, deployment pending
	StatusBuilding   SandboxStatus = "building"   // cloning / building image
	StatusRunning    SandboxStatus = "running"    // container up and reachable
	StatusHibernated SandboxStatus = "hibernated" // paused by idle timeout (reversible)
	StatusFailed     SandboxStatus = "failed"     // build/deploy failed
	StatusExpired    SandboxStatus = "expired"    // destroyed by lifetime worker (tombstone)
	StatusDeleted    SandboxStatus = "deleted"    // manually torn down before expiry
)

// DeploymentStatus tracks an individual build/deploy attempt.
type DeploymentStatus string

const (
	DeployPending  DeploymentStatus = "pending"
	DeployBuilding DeploymentStatus = "building"
	DeploySuccess  DeploymentStatus = "success"
	DeployFailed   DeploymentStatus = "failed"
)

// DeploymentTrigger records what started a deploy.
type DeploymentTrigger string

const (
	TriggerInitial      DeploymentTrigger = "initial"
	TriggerSaveRedeploy DeploymentTrigger = "save_redeploy"
	TriggerGithubPush   DeploymentTrigger = "github_push"
	TriggerManual       DeploymentTrigger = "manual"
	TriggerFork         DeploymentTrigger = "fork"
)

// DestructionReason explains why a sandbox was permanently destroyed.
type DestructionReason string

const (
	DestroyLifetimeExpired DestructionReason = "lifetime_expired"
	DestroyUserRequested   DestructionReason = "user_requested"
)

// SandboxMode controls whether a sandbox uses the full build pipeline or the
// live-development bind-mount path introduced in Phase 4.
type SandboxMode string

const (
	// SandboxModeDeployment is the default: every save triggers a full image
	// rebuild and a new container. No bind mount is used.
	SandboxModeDeployment SandboxMode = "deployment"
	// SandboxModeDevelopment mounts the workspace directly into a running dev
	// container. Source changes become visible inside the container immediately
	// after save. No Git commit or image rebuild is required.
	SandboxModeDevelopment SandboxMode = "development"
)

// ---- Models -------------------------------------------------------------

// User is a GitHub-authenticated account.
type User struct {
	ID          string `gorm:"type:uuid;primaryKey"`
	GithubID    int64  `gorm:"uniqueIndex;not null"`
	Username    string `gorm:"not null"`
	Email       string
	AvatarURL   string
	Bio         string    `gorm:"not null;default:''"`
	Pronouns    string    `gorm:"not null;default:''"`
	Location    string    `gorm:"not null;default:''"`
	Website     string    `gorm:"not null;default:''"`
	GithubToken []byte    `gorm:"not null"` // AES-GCM encrypted at rest
	CreatedAt   time.Time `gorm:"default:now()"`
}

// Repository is a GitHub repo a user has connected at least once.
type Repository struct {
	ID            string    `gorm:"type:uuid;primaryKey"`
	UserID        string    `gorm:"type:uuid;not null"`
	GithubURL     string    `gorm:"not null"`
	DefaultBranch string    `gorm:"not null;default:main"`
	CreatedAt     time.Time `gorm:"default:now()"`
}

// TableName keeps GORM from pluralizing to "repositorie".
func (Repository) TableName() string { return "repositories" }

// Sandbox is the core entity: one running backend instance with its own
// lifetime and idle-timeout controls.
type Sandbox struct {
	ID                 string        `gorm:"type:uuid;primaryKey"`
	Name               string        `gorm:"type:text;not null;default:''"`
	Slug               string        `gorm:"type:text;not null;default:''"`
	RepositoryID       string        `gorm:"type:uuid;not null"`
	ParentSandboxID    *string       `gorm:"type:uuid"`
	BranchName         string        `gorm:"not null"`
	Subdomain          string        `gorm:"uniqueIndex;not null"`
	Status             SandboxStatus `gorm:"not null;default:queued"`
	ContainerID        string
	ImageTag           string
	InternalPort       int
	IdleTimeoutSeconds int `gorm:"not null;default:900"`
	LastRequestAt      *time.Time

	LifetimeSeconds int64     `gorm:"not null;default:86400"`
	ExpiresAt       time.Time `gorm:"not null"`
	// ActivatedAt is when the sandbox first reached running, and is the instant
	// the lifetime clock starts from. It stays nil until then, which is what
	// tells a first activation apart from a redeploy.
	ActivatedAt       *time.Time
	DestroyedAt       *time.Time
	DestructionReason string

	// Resettable sliding expiration after hibernation
	HibernatedAt                *time.Time
	HibernatedExpirationSeconds int64 `gorm:"not null;default:7200"`
	WorkspaceRetentionSeconds   int64 `gorm:"not null;default:604800"`
	LifecycleVersion            int64 `gorm:"not null;default:1"`

	DetectedLanguage string         `gorm:"type:text"`
	BuildConfig      datatypes.JSON `gorm:"type:jsonb"`
	AISuggestedEnv   datatypes.JSON `gorm:"type:jsonb"`
	CreatedAt        time.Time      `gorm:"default:now()"`
	UpdatedAt        time.Time      `gorm:"default:now()"`

	// Development-preview mode columns (Phase 4).
	// SandboxMode is "deployment" (default) or "development".
	// In development mode the workspace is bind-mounted into a live container
	// instead of triggering a full image rebuild on every save.
	SandboxMode      SandboxMode `gorm:"column:sandbox_mode;type:text;not null;default:deployment"`
	DevContainerID   string      `gorm:"column:dev_container_id;type:text"`
	DevContainerPort int         `gorm:"column:dev_container_port"`
}

// LifetimeWarning records that a particular expiry threshold ("24h", "1h",
// "5m", or a proportional equivalent) has already been sent, so the warnings
// worker never duplicates notifications.
type LifetimeWarning struct {
	ID        string    `gorm:"type:uuid;primaryKey"`
	SandboxID string    `gorm:"type:uuid;uniqueIndex:uniq_sandbox_threshold,priority:1;not null"`
	Threshold string    `gorm:"uniqueIndex:uniq_sandbox_threshold,priority:2;not null"`
	SentAt    time.Time `gorm:"default:now()"`
}

// TableName matches the migration's 0001_init table name.
func (LifetimeWarning) TableName() string { return "sandbox_lifetime_warnings" }

// EnvVar is one decrypted-on-read environment variable per sandbox.
// The DB stores the AES-encrypted value; the API layer encrypts on write and
// decrypts only when injecting into a container.
type EnvVar struct {
	ID            string    `gorm:"type:uuid;primaryKey"`
	SandboxID     string    `gorm:"type:uuid;uniqueIndex:uniq_sandbox_key,priority:1;not null"`
	Key           string    `gorm:"uniqueIndex:uniq_sandbox_key,priority:2;not null"`
	Value         []byte    `gorm:"not null"` // encrypted
	IsAISuggested bool      `gorm:"not null;default:false"`
	CreatedAt     time.Time `gorm:"default:now()"`
	UpdatedAt     time.Time `gorm:"default:now()"`
}

// TableName matches the migration's 0001_init table name.
func (EnvVar) TableName() string { return "sandbox_env_vars" }

// SandboxDatabase is a sidecar DB container (per-sandbox, on the sandbox's
// private Docker network).
type SandboxDatabase struct {
	ID            string `gorm:"type:uuid;primaryKey"`
	SandboxID     string `gorm:"type:uuid;not null"`
	Engine        string `gorm:"not null"` // postgres | mysql | sqlite
	ContainerID   string
	ConnectionURL []byte    `gorm:"not null"` // encrypted
	ForkedFrom    *string   `gorm:"type:uuid"`
	CreatedAt     time.Time `gorm:"default:now()"`
}

// Deployment is one entry in a sandbox's deploy/build history.
type Deployment struct {
	ID                 string     `gorm:"type:uuid;primaryKey" json:"id"`
	SandboxID          string     `gorm:"type:uuid;not null" json:"sandbox_id"`
	Trigger            string     `gorm:"not null" json:"trigger"`
	Status             string     `gorm:"not null" json:"status"`
	LogExcerpt         string     `gorm:"type:text" json:"log_excerpt"`
	Builder            string     `gorm:"type:text" json:"builder,omitempty"`
	BuildDurationMs    *int64     `json:"build_duration_ms,omitempty"`
	CacheHit           *bool      `json:"cache_hit,omitempty"`
	ImageSizeBytes     *int64     `json:"image_size_bytes,omitempty"`
	RequestedRuntime   string     `gorm:"type:text" json:"requested_runtime,omitempty"`
	ResolvedRuntime    string     `gorm:"type:text" json:"resolved_runtime,omitempty"`
	RuntimeArtifactID  string     `gorm:"type:text" json:"runtime_artifact_id,omitempty"`
	ProvisioningStatus string     `gorm:"type:text" json:"provisioning_status,omitempty"`
	BuildFailureReason string     `gorm:"type:text" json:"build_failure_reason,omitempty"`
	StartedAt          time.Time  `gorm:"not null;default:now()" json:"started_at"`
	FinishedAt         *time.Time `json:"finished_at"`
}

// ResourceSnapshot is a persisted CPU/memory/network sample.
type ResourceSnapshot struct {
	ID               int64     `gorm:"primaryKey;autoIncrement" json:"id"`
	SandboxID        string    `gorm:"type:uuid;not null" json:"sandbox_id"`
	CPUPercent       float32   `gorm:"not null" json:"cpu_percent"`
	MemoryUsedBytes  int64     `gorm:"not null" json:"memory_used_bytes"`
	MemoryLimitBytes int64     `gorm:"not null" json:"memory_limit_bytes"`
	NetworkRxBytes   int64     `gorm:"not null" json:"network_rx_bytes"`
	NetworkTxBytes   int64     `gorm:"not null" json:"network_tx_bytes"`
	RecordedAt       time.Time `gorm:"not null;default:now()" json:"recorded_at"`
}

// FileEdit records that someone edited a file in a sandbox (optional audit trail).
type FileEdit struct {
	ID             string    `gorm:"type:uuid;primaryKey"`
	SandboxID      string    `gorm:"type:uuid;not null"`
	FilePath       string    `gorm:"not null"`
	EditedBy       string    `gorm:"type:uuid;not null"`
	EditedAt       time.Time `gorm:"not null;default:now()"`
	PushedToGithub bool      `gorm:"not null;default:false"`
}

// ---- Project & Collaboration Models -------------------------------------

type ProjectMemberRole string

const (
	ProjectMemberRoleOwner  ProjectMemberRole = "OWNER"
	ProjectMemberRoleEditor ProjectMemberRole = "EDITOR"
	ProjectMemberRoleViewer ProjectMemberRole = "VIEWER"
)

type ProjectMemberStatus string

const (
	ProjectMemberStatusActive  ProjectMemberStatus = "ACTIVE"
	ProjectMemberStatusPending ProjectMemberStatus = "PENDING"
)

type InvitationStatus string

const (
	InvitePending  InvitationStatus = "PENDING"
	InviteAccepted InvitationStatus = "ACCEPTED"
	InviteRejected InvitationStatus = "REJECTED"
	InviteRevoked  InvitationStatus = "REVOKED"
	InviteExpired  InvitationStatus = "EXPIRED"
)

type Project struct {
	ID           string              `gorm:"type:uuid;primaryKey" json:"id"`
	Name         string              `gorm:"not null" json:"name"`
	Description  string              `gorm:"not null;default:''" json:"description"`
	IsDefault    bool                `gorm:"not null;default:false" json:"isDefault"`
	CreatedBy    string              `gorm:"type:uuid;not null" json:"createdBy"`
	CreatedAt    time.Time           `gorm:"not null;default:now()" json:"createdAt"`
	UpdatedAt    time.Time           `gorm:"not null;default:now()" json:"updatedAt"`
	Members      []ProjectMember     `gorm:"foreignKey:ProjectID" json:"members,omitempty"`
	Repositories []ProjectRepository `gorm:"foreignKey:ProjectID" json:"repositories,omitempty"`
	Sandboxes    []ProjectSandbox    `gorm:"foreignKey:ProjectID" json:"sandboxes,omitempty"`
}

type ProjectRepository struct {
	ID            string    `gorm:"type:uuid;primaryKey" json:"id"`
	ProjectID     string    `gorm:"type:uuid;not null;index" json:"projectId"`
	Name          string    `gorm:"not null" json:"name"`
	GitURL        string    `gorm:"not null" json:"gitUrl"`
	DefaultBranch string    `gorm:"not null;default:main" json:"defaultBranch"`
	CreatedAt     time.Time `gorm:"not null;default:now()" json:"createdAt"`
	UpdatedAt     time.Time `gorm:"not null;default:now()" json:"updatedAt"`
}

type ProjectMember struct {
	ID               string              `gorm:"type:uuid;primaryKey" json:"id"`
	ProjectID        string              `gorm:"type:uuid;not null;index" json:"projectId"`
	UserID           string              `gorm:"type:uuid;not null;index" json:"userId"`
	User             *User               `gorm:"foreignKey:UserID" json:"user,omitempty"`
	Role             ProjectMemberRole   `gorm:"not null" json:"role"`
	CanManageSecrets bool                `gorm:"not null;default:false" json:"canManageSecrets"`
	Status           ProjectMemberStatus `gorm:"not null;default:'ACTIVE'" json:"status"`
	InvitedBy        *string             `gorm:"type:uuid" json:"invitedBy,omitempty"`
	InvitedAt        time.Time           `gorm:"not null;default:now()" json:"invitedAt"`
	AcceptedAt       *time.Time          `json:"acceptedAt,omitempty"`
	CreatedAt        time.Time           `gorm:"not null;default:now()" json:"createdAt"`
	UpdatedAt        time.Time           `gorm:"not null;default:now()" json:"updatedAt"`
}

type ProjectInvitation struct {
	ID         string            `gorm:"type:uuid;primaryKey" json:"id"`
	ProjectID  string            `gorm:"type:uuid;not null;index" json:"projectId"`
	Project    *Project          `gorm:"foreignKey:ProjectID" json:"project,omitempty"`
	InviterID  string            `gorm:"type:uuid;not null" json:"inviterId"`
	Inviter    *User             `gorm:"foreignKey:InviterID" json:"inviter,omitempty"`
	InviteeID  string            `gorm:"type:uuid;not null;index" json:"inviteeId"`
	Invitee    *User             `gorm:"foreignKey:InviteeID" json:"invitee,omitempty"`
	Role       ProjectMemberRole `gorm:"not null" json:"role"`
	Status     InvitationStatus  `gorm:"not null;default:'PENDING';index" json:"status"`
	ExpiresAt  time.Time         `gorm:"not null" json:"expiresAt"`
	AcceptedAt *time.Time        `json:"acceptedAt,omitempty"`
	CreatedAt  time.Time         `gorm:"not null;default:now()" json:"createdAt"`
	UpdatedAt  time.Time         `gorm:"not null;default:now()" json:"updatedAt"`
}

type ProjectSandbox struct {
	ProjectID string    `gorm:"type:uuid;index;not null" json:"projectId"`
	SandboxID string    `gorm:"type:uuid;primaryKey;uniqueIndex;not null" json:"sandboxId"`
	CreatedAt time.Time `gorm:"not null;default:now()" json:"createdAt"`
}

type AuditEvent struct {
	ID        string         `gorm:"type:uuid;primaryKey" json:"id"`
	ProjectID *string        `gorm:"type:uuid;index" json:"projectId,omitempty"`
	UserID    *string        `gorm:"type:uuid" json:"userId,omitempty"`
	Action    string         `gorm:"not null" json:"action"`
	Resource  string         `gorm:"not null" json:"resource"`
	Details   datatypes.JSON `json:"details,omitempty"`
	CreatedAt time.Time      `gorm:"not null;default:now()" json:"createdAt"`
}

type SandboxSubdomainAlias struct {
	ID        string    `gorm:"type:uuid;primaryKey" json:"id"`
	SandboxID string    `gorm:"type:uuid;not null;index" json:"sandboxId"`
	Subdomain string    `gorm:"not null;uniqueIndex" json:"subdomain"`
	CreatedAt time.Time `gorm:"not null;default:now()" json:"createdAt"`
}

func (SandboxSubdomainAlias) TableName() string {
	return "sandbox_subdomain_aliases"
}
