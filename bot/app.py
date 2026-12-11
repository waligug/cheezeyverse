from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from . import config as config_module
from .announce import Announcer
from .draftq import DraftQueue, Post
from .events import EventFeed
from .handlers import Handlers
from .links import Links
from .mapping import Mapping
from .newplayers import NewPlayerWatch
from .sitedata import SiteData
from .store import Store
from .templates import TemplateBook

log = logging.getLogger("cheezeybot")


class Runtime:
    def __init__(self, cfg):
        self.cfg = cfg
        self.store = Store(cfg.state_file)
        self.links = Links(cfg.site_url)
        self.site = SiteData(cfg.web_data, cfg.site_url)
        self.mapping = Mapping(cfg.supabase_url, cfg.supabase_key, cfg.mapping_file)
        self.queue = DraftQueue(self.store, cfg.draft_pick_seconds)
        self.book = TemplateBook(cfg.templates_dir, self.store)
        self.announcer = Announcer(cfg, self.book, self.mapping, self.links, self.queue)
        self.feed = EventFeed(cfg.events_dir, self.store)
        self.handlers = Handlers(cfg, self.site, self.mapping, self.links)
        self.newplayers = NewPlayerWatch(cfg.supabase_url, cfg.supabase_key, self.store, self.book,
                                         every=cfg.new_player_seconds, node=cfg.node,
                                         portraits=Path(cfg.state_file).parent / "portraits")

    def process_new_events(self) -> list[Post]:
        self.mapping.ensure_fresh()
        posts: list[Post] = []
        for event in self.feed.new_events():
            try:
                posts.extend(self.announcer.handle(event))
            except Exception:
                log.exception("event %s failed", event.get("id"))
                posts.append(Post("ops", f"Bot could not process event {event.get('id')} ({event.get('type')})."))
            self.feed.mark(event)
        try:
            posts.extend(self.newplayers.poll())
        except Exception:
            log.exception("new player poll failed")
        self.store.save()
        return posts


def build_client(rt: Runtime):
    import discord
    from discord import app_commands

    intents = discord.Intents.default()
    cfg = rt.cfg
    h = rt.handlers

    class Bot(discord.Client):
        def __init__(self):
            super().__init__(intents=intents)
            self.tree = app_commands.CommandTree(self)

        async def setup_hook(self):
            register_commands(self.tree)
            guild = discord.Object(cfg.guild_id) if cfg.guild_id else None
            if guild:
                self.tree.copy_global_to(guild=guild)
                await self.tree.sync(guild=guild)
            else:
                await self.tree.sync()
            self.loop.create_task(event_loop(self))
            self.loop.create_task(draft_loop(self))

    async def send(client, post: Post):
        channel_id = cfg.channel(post.channel)
        if not channel_id:
            log.warning("no channel configured for %s", post.channel)
            return
        card = post.embed
        attach = None
        if post.file and Path(post.file).is_file():
            attach = discord.File(post.file, filename=Path(post.file).name if not card else "portrait.png")
        elif card and str((card.get("image") or {}).get("url", "")).startswith("attachment://"):
            card = {k: v for k, v in card.items() if k != "image"}  # the picture is gone: no broken image
        try:
            channel = client.get_channel(channel_id) or await client.fetch_channel(channel_id)
            await channel.send(
                content=post.content or None,
                embed=discord.Embed.from_dict(card) if card else None,
                file=attach,
                allowed_mentions=discord.AllowedMentions(users=True, roles=False, everyone=False),
            )
        except discord.DiscordException:
            log.exception("send to %s failed", post.channel)

    async def event_loop(client):
        await client.wait_until_ready()
        while not client.is_closed():
            try:
                for post in await asyncio.to_thread(rt.process_new_events):
                    await send(client, post)
            except Exception:
                log.exception("event loop")
            await asyncio.sleep(cfg.poll_seconds)

    async def draft_loop(client):
        await client.wait_until_ready()
        while not client.is_closed():
            post = rt.queue.pop_due()
            if post:
                rt.store.save()
                await send(client, post)
            await asyncio.sleep(1)

    async def reply(interaction, embed_dict, ephemeral=False):
        await interaction.response.send_message(embed=discord.Embed.from_dict(embed_dict), ephemeral=ephemeral)

    async def player_choices(interaction, current: str):
        rows = await asyncio.to_thread(rt.site.find_players, current, 25)
        return [app_commands.Choice(name=str(r.get("name"))[:100], value=str(r.get("name"))[:100]) for r in rows]

    async def league_choices(interaction, current: str):
        rows = await asyncio.to_thread(h.league_choices)
        return [app_commands.Choice(name=n, value=k) for n, k in rows if current.lower() in n.lower()][:25]

    def register_commands(tree):
        @tree.command(name="me", description="Your player")
        async def me(interaction: discord.Interaction):
            await reply(interaction, await asyncio.to_thread(h.me, interaction.user.id), ephemeral=True)

        @tree.command(name="player", description="Look up any player")
        @app_commands.autocomplete(name=player_choices)
        async def player(interaction: discord.Interaction, name: str):
            await reply(interaction, await asyncio.to_thread(h.player, name))

        @tree.command(name="standings", description="League standings")
        @app_commands.autocomplete(league=league_choices)
        async def standings(interaction: discord.Interaction, league: str | None = None):
            await reply(interaction, await asyncio.to_thread(h.standings, league))

        @tree.command(name="leaders", description="League leaders")
        @app_commands.autocomplete(league=league_choices)
        async def leaders(interaction: discord.Interaction, league: str | None = None):
            await reply(interaction, await asyncio.to_thread(h.leaders, league))

        @tree.command(name="schedule", description="Schedule and recent finals")
        @app_commands.autocomplete(league=league_choices)
        async def schedule(interaction: discord.Interaction, league: str | None = None, team: str = ""):
            await reply(interaction, await asyncio.to_thread(h.schedule, league, team))

        @tree.command(name="draftboard", description="The draft big board")
        async def draftboard(interaction: discord.Interaction):
            await reply(interaction, await asyncio.to_thread(h.draftboard))

        @tree.command(name="tree", description="A player's build")
        @app_commands.autocomplete(name=player_choices)
        async def tree_cmd(interaction: discord.Interaction, name: str | None = None):
            await reply(interaction, await asyncio.to_thread(h.tree, interaction.user.id, name))

        sim = app_commands.Group(name="sim", description="Sim control (admins)")

        def add_sim(action: str, description: str):
            @sim.command(name=action, description=description)
            async def run(interaction: discord.Interaction):
                if not h.is_admin(interaction.user.id):
                    await reply(interaction, h.sim(action, interaction.user.id), ephemeral=True)
                    return
                await interaction.response.defer(ephemeral=True)
                embed = await asyncio.to_thread(h.sim, action, interaction.user.id)
                await interaction.followup.send(embed=discord.Embed.from_dict(embed), ephemeral=True)

        for action, description in (("pause", "Pause the daily sim"), ("resume", "Resume the daily sim"),
                                    ("now", "Run a sim now"), ("log", "Show engine status")):
            add_sim(action, description)
        tree.add_command(sim)

    return Bot()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    cfg = config_module.load()
    if not cfg.token:
        raise SystemExit("DISCORD_TOKEN is not set. See bot/SETUP.md.")
    rt = Runtime(cfg)
    build_client(rt).run(cfg.token, log_handler=None)
