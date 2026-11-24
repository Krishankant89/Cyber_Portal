import asyncio


class SSEBroadcaster:
    """In-process pub/sub for Server-Sent Events."""

    def __init__(self):
        self._subscribers: list[asyncio.Queue] = []

    async def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._subscribers.append(q)
        return q

    async def unsubscribe(self, queue: asyncio.Queue):
        try:
            self._subscribers.remove(queue)
        except ValueError:
            pass

    async def publish(self, message: dict):
        dead = []
        for q in self._subscribers:
            try:
                q.put_nowait(message)
            except asyncio.QueueFull:
                dead.append(q)
        for q in dead:
            await self.unsubscribe(q)


# Single shared instance imported by api/complaints.py
sse_broadcaster = SSEBroadcaster()
