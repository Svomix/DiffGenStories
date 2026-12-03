TASKS_EXCHANGE = "diffgen.tasks"
EVENTS_EXCHANGE = "diffgen.events"

CV_TASKS_QUEUE = "cv_generation_tasks"
CV_GENERATE_ROUTING_KEY = "cv.generate"

NOTIFICATION_EVENTS_QUEUE = "notification_events"
NOTIFICATION_BINDING_KEY = "event.#"

EVENT_STORY_ANALYZED = "event.story.analyzed"
EVENT_GENERATION_STARTED = "event.generation.started"
EVENT_SCENE_READY = "event.scene.ready"
EVENT_SCENE_FAILED = "event.scene.failed"
EVENT_STORY_COMPLETED = "event.story.completed"
EVENT_QUEUE_PURGED = "event.admin.queue_purged"

MANAGED_QUEUES: tuple[str, ...] = (
    CV_TASKS_QUEUE,
    NOTIFICATION_EVENTS_QUEUE,
)