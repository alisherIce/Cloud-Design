from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()

task_labels = Table(
    "task_labels",
    Base.metadata,
    Column("task_id", ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True),
    Column("label_id", ForeignKey("labels.id", ondelete="CASCADE"), primary_key=True),
)


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (UniqueConstraint("owner_id", "name", name="uq_projects_owner_name"),)

    id = Column(Integer, primary_key=True)
    owner_id = Column(Integer, nullable=False, index=True)
    name = Column(String(80), nullable=False)
    color = Column(String(24), nullable=False, default="#d94b3d", server_default="#d94b3d")
    created_at_utc = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    tasks = relationship("Task", back_populates="project")


class Label(Base):
    __tablename__ = "labels"
    __table_args__ = (UniqueConstraint("owner_id", "name", name="uq_labels_owner_name"),)

    id = Column(Integer, primary_key=True)
    owner_id = Column(Integer, nullable=False, index=True)
    name = Column(String(40), nullable=False)
    color = Column(String(24), nullable=False, default="#8b5cf6", server_default="#8b5cf6")
    tasks = relationship("Task", secondary=task_labels, back_populates="labels")


class Task(Base):
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True)
    owner_id = Column(Integer, index=True, nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False, default="", server_default="")
    done = Column(Boolean, nullable=False, default=False, server_default="false")
    priority = Column(Integer, nullable=False, default=4, server_default="4")
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    local_due_date = Column(Date, nullable=True)
    due_at_utc = Column(DateTime(timezone=True), nullable=True)
    is_all_day = Column(Boolean, nullable=False, default=False, server_default="false")
    duration_minutes = Column(Integer, nullable=True)
    created_at_utc = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at_utc = Column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    schedule_updated_at_utc = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    google_event_id = Column(String(512), nullable=True)
    google_sync_suppressed = Column(Boolean, nullable=False, default=False, server_default="false")

    project = relationship("Project", back_populates="tasks")
    labels = relationship("Label", secondary=task_labels, back_populates="tasks")


class CalendarConnection(Base):
    __tablename__ = "calendar_connections"

    id = Column(Integer, primary_key=True)
    owner_id = Column(Integer, nullable=False, unique=True, index=True)
    email = Column(String(320), nullable=True)
    calendar_id = Column(String(320), nullable=False, default="primary", server_default="primary")
    encrypted_refresh_token = Column(Text, nullable=False)
    sync_enabled = Column(Boolean, nullable=False, default=False, server_default="false")
    sync_token = Column(Text, nullable=True)
    updated_at_utc = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class CalendarEventCache(Base):
    __tablename__ = "calendar_event_cache"
    __table_args__ = (UniqueConstraint("owner_id", "google_event_id", name="uq_calendar_owner_event"),)

    id = Column(Integer, primary_key=True)
    owner_id = Column(Integer, nullable=False, index=True)
    google_event_id = Column(String(512), nullable=False)
    title = Column(String(500), nullable=False)
    starts_at_utc = Column(DateTime(timezone=True), nullable=True)
    ends_at_utc = Column(DateTime(timezone=True), nullable=True)
    local_start_date = Column(Date, nullable=True)
    local_end_date = Column(Date, nullable=True)
    timezone_name = Column(String(100), nullable=True)
    is_all_day = Column(Boolean, nullable=False, default=False, server_default="false")
    google_updated_at_utc = Column(DateTime(timezone=True), nullable=True)


class OAuthState(Base):
    __tablename__ = "oauth_states"

    state_hash = Column(String(64), primary_key=True)
    owner_id = Column(Integer, nullable=False, index=True)
    expires_at_utc = Column(DateTime(timezone=True), nullable=False)
    created_at_utc = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
