import asyncio, aiosqlite

async def q():
    async with aiosqlite.connect('/app/data/bot.db') as db:
        db.row_factory = aiosqlite.Row

        # What's in the buffer
        cur = await db.execute("SELECT call_id, comment, received_at FROM webhook_comments")
        rows = await cur.fetchall()
        print('=== Buffer contents ===')
        for r in rows:
            d = dict(r)
            d['comment'] = str(d['comment'])[:80]
            print(d)

        # Is that call_id already in calls table?
        for r in rows:
            cur2 = await db.execute("SELECT id, status FROM calls WHERE id = ?", (r['call_id'],))
            row2 = await cur2.fetchone()
            print(f"call {r['call_id']} in DB: {dict(row2) if row2 else 'NOT YET'}")

asyncio.run(q())
