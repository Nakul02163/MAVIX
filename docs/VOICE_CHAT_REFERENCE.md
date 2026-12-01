# Voice Chat Reference — MiniLauncher Website

> **Status:** Reference / design spec only. **No code has been written for this feature.**
> Product direction: website-first social hub + download page + voice rooms. The
> Minecraft launcher stays a simple game-launching tool.

---

## 1. One-line idea

Ek website jo Minecraft launcher download bhi karti hai aur usi website par
**Discord-jaisi private voice rooms** deti hai — jahan har user apni limited-capacity
room bana sakta hai jisme **sirf uske dost** aa sakte hain.

**Asli product website hai. Launcher sirf game chalane ka tool hai.**

---

## 2. Product principles

1. **Website hi hub hai** — `/download`, `/rooms`, `/room/[id]` ek hi jagah.
2. **Launcher simple rahe** — sirf game launch, auto-update, mods/skins/backups.
3. **Voice browser me** — alag Discord app kholne ki zarurat nahi.
4. **Host ka full control** — capacity, visibility, PIN, knock, lock, kick, ban.
5. **Verified users only** — Microsoft/Minecraft account se login mandatory.
6. **Hinglish first** —desi UX copy, Indian player ke liye.
7. **Server-side permission** — client par bharosa nahi.

---

## 3. Roles aur permission matrix

| Action | Host | Mod | Member | Outsider |
| --- | --- | --- | --- | --- |
| Speak / listen | ✅ | ✅ | ✅ | ❌ |
| Mute / deafen self | ✅ | ✅ | ✅ | ❌ |
| Mute another user | ✅ | ✅ | ❌ | ❌ |
| Kick member | ✅ | ✅ | ❌ | ❌ |
| Ban member | ✅ | ❌ | ❌ | ❌ |
| Lock room | ✅ | ❌ | ❌ | ❌ |
| Change capacity / PIN / visibility | ✅ | ❌ | ❌ | ❌ |
| Approve / deny join request | ✅ | ✅ | ❌ | ❌ |
| Generate invite token | ✅ | ✅ | ❌ | ❌ |
| Start "Play Minecraft" deep link | ✅ | ✅ | ✅ | ❌ |

Roles stored in `room_members.role`: `host | mod | member`.

---

## 4. Room visibility modes

| Mode | Behaviour |
| --- | --- |
| `public` | Room directory me dikhta hai. Capacity ho to koi bhi verified user join kar sakta hai. |
| `link_only` | Directory me nahi. Sirf invite link/PIN se aane wala join kar sakta hai. |
| `friends_only` ⭐ | Sirf owner ke **accepted friends** + existing room members. Seat khali ho to bhi random user block. |

Extra safety layers (sab combine ho sakte hain):

- **Knock / Request to join** — owner ko popup, `Allow` / `Deny`.
- **Room PIN** — optional 4–6 digit code.
- **Lock room** — ek click se naye joins band; andar wale nahi nikalte.
- **Kick + Ban** — host/mod control.
- **Invite token** — `expires_at` + `max_uses` ke saath link; leak ho to bhi control.
- **Verified MC account** — bots/alt block.
- **Atomic capacity check** — Redis counter, race condition me 9th banda nahi ghusega.

---

## 5. Data model (Postgres)

```sql
users(
  id uuid pk,
  username text not null,
  mc_uuid uuid unique not null,
  avatar_url text,
  created_at timestamptz default now()
);

friends(
  user_id uuid references users(id),
  friend_id uuid references users(id),
  status text check (status in ('pending','accepted','blocked')),
  created_at timestamptz default now(),
  primary key (user_id, friend_id)
);

rooms(
  id uuid pk,
  name text not null,
  owner_id uuid references users(id),
  capacity int check (capacity between 2 and 32),
  visibility text check (visibility in ('public','link_only','friends_only')),
  password_hash text,                 -- null = no PIN
  locked boolean default false,
  region text default 'in',
  created_at timestamptz default now()
);

room_members(
  room_id uuid references rooms(id),
  user_id uuid references users(id),
  role text check (role in ('host','mod','member')),
  joined_at timestamptz default now(),
  primary key (room_id, user_id)
);

room_bans(
  room_id uuid references rooms(id),
  user_id uuid references users(id),
  banned_by uuid references users(id),
  reason text,
  created_at timestamptz default now(),
  primary key (room_id, user_id)
);

join_requests(
  id uuid pk,
  room_id uuid references rooms(id),
  user_id uuid references users(id),
  status text check (status in ('pending','approved','denied')),
  created_at timestamptz default now()
);

invites(
  id uuid pk,
  room_id uuid references rooms(id),
  token text unique not null,
  expires_at timestamptz not null,
  max_uses int not null,
  used_count int default 0,
  created_by uuid references users(id),
  created_at timestamptz default now()
);
```

**Redis keys**

```
room:{roomId}:count        -- live member count (atomic INCR/DECR)
room:{roomId}:locked       -- mirror of rooms.locked for fast check
invite:{token}:uses        -- atomic invite usage counter
voice:{roomId}:session     -- LiveKit room name / metadata
```

---

## 6. Join decision flow (server-side)

```text
REQUEST join(roomId, { pin?, inviteToken? })
  │
  ├─ user verified?            no  → 401 VERIFY_REQUIRED
  ├─ room exists?              no  → 404 ROOM_NOT_FOUND
  ├─ user banned?              yes → 403 BANNED
  ├─ room.locked?              yes → 423 ROOM_LOCKED
  ├─ capacity full?            yes → 409 ROOM_FULL
  │     (atomic Redis INCR with TTL lock, then confirm in DB)
  ├─ visibility checks:
  │     public      → ok
  │     link_only   → valid inviteToken required
  │     friends_only→ owner accepted friend OR existing member
  ├─ PIN required?             wrong → 403 BAD_PIN
  ├─ room.knock required?      yes  → create join_requests(pending), wait for host
  │
  └─ ALL PASS
       → mint short-lived signed join token (JWT, 60s TTL)
       → add room_members(member)
       → return { joinToken, liveKitUrl, roomName }
            │
            └─ client connects to LiveKit using joinToken ONLY
```

**Golden rule:** permission check server pe → signed join token → SFU connect.
Direct SFU hit karne se koi nahi ghus sakta. Token me `roomId`, `userId`, `role`,
`exp` hota hai; SFU middleware token verify karta hai.

---

## 7. Socket.IO events

| Event | Direction | Payload | Purpose |
| --- | --- | --- | --- |
| `room:join-request` | client → server | `{ roomId }` | Knock bhejna |
| `room:request-new` | server → host/mod | `{ requestId, user }` | Host ko popup |
| `room:request-decision` | client → server | `{ requestId, approve: bool }` | Allow/Deny |
| `room:request-result` | server → requester | `{ approved: bool }` | Result |
| `room:member-joined` | server → room | `{ user, role }` | Presence update |
| `room:member-left` | server → room | `{ userId }` | Presence update |
| `room:speaking` | server → room | `{ userId, speaking: bool }` | Green ring |
| `room:locked` | server → room | `{ locked: bool }` | Lock toggle |
| `room:kick` | host/mod → server | `{ userId, ban: bool }` | Kick/ban |
| `room:capacity` | host → server | `{ capacity }` | Capacity change |
| `room:invite-created` | server → host | `{ token, expiresAt }` | New invite link |

Rooms broadcast ke liye `io.to(roomId).emit(...)` use karo — raw WebSocket se
request/approve events aasan hote hain.

---

## 8. REST endpoints (reference)

```
POST   /api/auth/[...nextauth]        Microsoft login
GET    /api/friends                   list + status
POST   /api/friends/request           { username }
POST   /api/friends/accept            { userId }

POST   /api/rooms                     create { name, capacity, visibility, pin }
GET    /api/rooms                     directory (public only)
GET    /api/rooms/:id                 room detail (permission filtered)
PATCH  /api/rooms/:id                 { capacity, visibility, pin, locked }
DELETE /api/rooms/:id                 delete (host only)

POST   /api/rooms/:id/join            { pin?, inviteToken? } → join token
POST   /api/rooms/:id/leave
POST   /api/rooms/:id/invites         { expiresIn, maxUses }
POST   /api/rooms/:id/kick            { userId, ban }

GET    /api/releases/latest           launcher version manifest (auto-update)
GET    /api/download                  → R2 signed URL for MiniLauncher.exe
```

---

## 9. Join token (JWT payload)

```json
{
  "sub": "user-uuid",
  "room": "room-uuid",
  "role": "member",
  "sid": "socket-session-id",
  "iat": 1730000000,
  "exp": 1730000060
}
```

- TTL **60 seconds** — expire hone par client ko fresh token mangna padta hai.
- Secret server-side env me; client ko kabhi na bhejo.

---

## 10. Client state machine

```text
idle → authenticating → joining → waiting-approval → connecting → connected
                                        │                 │
                                        └─ denied → idle   └─ error → idle
```

UI states: `idle`, `knocking`, `approved`, `connecting`, `in-room`, `muted`,
`deafened`, `speaking`, `reconnecting`.

---

## 11. UI screens + Hinglish copy

**/rooms**
- Header: `Apne dost ke saath room banao 🎧`
- Cards: room name, `4/8 log`, `Dost hi aayein` / `Link se` / `Sab ke liye`, Join button.
- Sidebar: Friends online, pending requests.

**Create room form**
- Naam, capacity slider **2–32**, visibility radio (Public / Link-only / Friends-only ⭐),
  optional PIN 4–6 digit, `Knock on` toggle.

**Room me**
- Member tiles with speaking ring (frost blue / blood red accent).
- Controls: Mic, Headphone, Lock, Invite, Kick/Ban, Leave.
- Primary CTA: **"Chalo Khelo 🎮"**.

**Deep link**
```
mcvoice://play?room=<roomId>&server=<ip:port>&modpack=v1.2
```
- Launcher installed → open with deep link → MC start with given server/modpack.
- Launcher nahi → `/download` page dikhao.

**Mini popup (MVP visibility fix)**
```js
window.open('/room/abc?mini=1', '_blank', 'width=280,height=180')
```
Chhoti window with speaking indicators — game me alt-tab ki zarurat nahi.

---

## 12. Voice stack

| Layer | Choice | Why |
| --- | --- | --- |
| Frontend | Next.js App Router + Tailwind + Zustand | Fast MVP, clean UI |
| Auth | NextAuth + Microsoft (Xbox/Minecraft) | Verified MC account |
| Signaling | Socket.IO | Room broadcast + request/approve events |
| Voice | **LiveKit** (MVP), mediasoup (later) | LiveKit fastest; mediasoup = full control |
| DB | Postgres (Neon/Supabase) | Rooms/friends/invites |
| Cache | Redis (Upstash) | Atomic capacity counter |
| Download | Cloudflare R2 + version manifest JSON | Auto-update |

LiveKit client features: mute, deafen, speaking detection, device selector,
reconnect policy, `audioOnly: true`.

---

## 13. Security rules

1. Permission check **sirf server pe**.
2. Join token short-lived + signed.
3. SFU middleware token verify kare bina connect na kare.
4. Capacity atomic Redis counter; DB me final confirm.
5. Invite usage atomic `INCR`; `max_uses` exceed par reject.
6. PIN hash stored (bcrypt/argon2), plain text nahi.
7. `friends_only` me owner ke accepted friends + members hi.
8. Ban check har join aur har socket event par.
9. Rate-limit: knock, invite create, PIN attempts.
10. No telemetry, no analytics SDK.

---

## 14. Error codes / messages (Hinglish)

| Code | Message |
| --- | --- |
| `VERIFY_REQUIRED` | "Pehle Microsoft account se login karo." |
| `ROOM_FULL` | "Room bhar gaya hai — thodi der baad try karo." |
| `ROOM_LOCKED` | "Host ne room lock kar diya hai." |
| `BANNED` | "Tumhe is room se ban kiya gaya hai." |
| `BAD_PIN` | "PIN galat hai." |
| `NOT_FRIEND` | "Ye sirf dost ke liye room hai." |
| `REQUEST_PENDING` | "Host tumhare request ko dekh raha hai…" |
| `REQUEST_DENIED` | "Host ne request reject kar di." |
| `INVITE_EXPIRED` | "Invite link expire ho gaya." |

---

## 15. Environment variables

```env
NEXTAUTH_SECRET=
AZURE_CLIENT_ID=
AZURE_CLIENT_SECRET=
DATABASE_URL=
REDIS_URL=
LIVEKIT_URL=
LIVEKIT_API_KEY=
LIVEKIT_API_SECRET=
R2_ACCOUNT_ID=
R2_ACCESS_KEY_ID=
R2_SECRET_ACCESS_KEY=
R2_BUCKET=
JOIN_TOKEN_SECRET=
```

---

## 16. Roadmap (~8–10 hafte)

| Phase | Kaam | Time |
| --- | --- | --- |
| 1 | Auth + friends + room CRUD + basic UI | 2 hafte |
| 2 | Socket.IO signaling + permission engine + join token | 1–2 hafte |
| 3 | Browser WebRTC voice — mute, deafen, speaking ring | 1–2 hafte |
| 4 | Privacy layer — knock, PIN, lock, kick/ban, invite expiry | 1 hafte |
| 5 | Download page + `mcvoice://` deep link + "Chalo Khelo" | 1 hafte |
| 6 | Mini overlay + optional proximity voice + polish | 3 hafte |

---

## 17. Acceptance criteria (MVP)

- [ ] Microsoft login se verified user hi room bana/join kar sakta hai.
- [ ] Capacity 2–32; 9th user blocked even under concurrent joins.
- [ ] `friends_only` room me outsider block, khali seat ke bawajood.
- [ ] Knock → host popup → Allow/Deny → requester ko result.
- [ ] PIN galat par join nahi.
- [ ] Lock ke baad naye join block, existing members connected rahte hain.
- [ ] Kick + ban effective turant (socket disconnect).
- [ ] Invite expiry aur max_uses enforce.
- [ ] Direct LiveKit hit bina token ke fail.
- [ ] Voice browser me chalao; game focus me bhi audio chalti hai.
- [ ] `mcvoice://` deep link launcher/download dono cases handle karta hai.
- [ ] Zero telemetry, allowlist policy unchanged.

---

## 18. Open decisions

- LiveKit cloud vs self-host (cost vs control).
- Proximity voice Phase 6 me ya never.
- Free tier capacity limit (MVP me 4, Pro me 32).
- Mini popup vs PWA vs launcher overlay — MVP me popup.

---

## 19. Final one-liner

> Discord hai sab ke liye, tumhara hai **"mere dosto ke liye"** — launcher bhi
> wahi se milega, VC bhi wahi hoga, game bhi wahin se shuru hoga.
> Ek hi tab, ek hi jagah, poora desi gaming ghar. 🏠🎮🎧

---

**Note:** Ye sirf reference hai. Is feature ka **koi code abhi nahi likha gaya**
aur koi service/hosting setup nahi kiya gaya.
