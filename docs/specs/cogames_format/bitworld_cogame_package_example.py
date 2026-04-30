import json

from cogame_package_spec import (
    AntNodeSpec,
    CogameExecutables,
    CogameFormats,
    CogamePackageSpec,
    ConfigFieldSpec,
    ConfigSpec,
    DeveloperSpec,
    EdgeSpec,
    EpisodeGraphSpec,
    ExecutablePortSpec,
    ExecutableSpec,
    ExperienceFormatSpec,
    GameSpec,
    LocationSpec,
    MessageSpec,
    PayloadSpec,
    PortRef,
    ScoreFormatSpec,
    StateFormatSpec,
    WireFormatSpec,
)

BITSCREEN_DOC = LocationSpec.package("docs/bitscreen_protocol.md")
GLOBAL_STATE_DOC = LocationSpec.package("docs/global_protocol.md")
REWARD_DOC = LocationSpec.package("docs/reward_spec.md")
SCORE_SCHEMA = LocationSpec.package("schemas/score_vector.schema.json")
AMONG_THEM_PACKAGE_REF = "among_them"

BITSCREEN_WIRE = WireFormatSpec(
    name="bitscreen",
    transport="websocket",
    description="Server/client protocol for player observations and actions.",
    messages=[
        MessageSpec(
            name="screenFrame",
            flow="server -> client",
            payload=PayloadSpec(
                encoding="bytes",
                schema_ref=BITSCREEN_DOC,
                message="ScreenFrame",
                fixed_size_bytes=8192,
            ),
            description="Complete 128x128 player observation frame, packed as two 4-bit palette indices per byte.",
        ),
        MessageSpec(
            name="buttonState",
            flow="client -> server",
            payload=PayloadSpec(
                encoding="bytes",
                schema_ref=BITSCREEN_DOC,
                message="ButtonState",
                fixed_size_bytes=2,
            ),
            description="Controller packet containing a packet kind byte and current button bitmask.",
        ),
        MessageSpec(
            name="chat",
            flow="client -> server",
            payload=PayloadSpec(
                encoding="bytes",
                schema_ref=BITSCREEN_DOC,
                message="Chat",
                max_size_bytes=4097,
            ),
        ),
    ],
)

BITWORLD_STATE = StateFormatSpec(
    name="bitworld-global-state",
    transport="websocket",
    description="Server/observer protocol for full-state visualization.",
    messages=[
        MessageSpec(
            name="defineSprite",
            flow="server -> observer",
            payload=PayloadSpec(encoding="bytes", schema_ref=GLOBAL_STATE_DOC, message="DefineSprite"),
        ),
        MessageSpec(
            name="defineObject",
            flow="server -> observer",
            payload=PayloadSpec(
                encoding="bytes", schema_ref=GLOBAL_STATE_DOC, message="DefineObject", fixed_size_bytes=12
            ),
        ),
        MessageSpec(
            name="deleteObject",
            flow="server -> observer",
            payload=PayloadSpec(
                encoding="bytes", schema_ref=GLOBAL_STATE_DOC, message="DeleteObject", fixed_size_bytes=3
            ),
        ),
        MessageSpec(
            name="clearObjects",
            flow="server -> observer",
            payload=PayloadSpec(
                encoding="bytes", schema_ref=GLOBAL_STATE_DOC, message="ClearObjects", fixed_size_bytes=1
            ),
        ),
        MessageSpec(
            name="setViewport",
            flow="server -> observer",
            payload=PayloadSpec(
                encoding="bytes", schema_ref=GLOBAL_STATE_DOC, message="SetViewport", fixed_size_bytes=6
            ),
        ),
        MessageSpec(
            name="defineLayer",
            flow="server -> observer",
            payload=PayloadSpec(
                encoding="bytes", schema_ref=GLOBAL_STATE_DOC, message="DefineLayer", fixed_size_bytes=4
            ),
        ),
        MessageSpec(
            name="inputText",
            flow="observer -> server",
            payload=PayloadSpec(encoding="bytes", schema_ref=GLOBAL_STATE_DOC, message="InputText"),
        ),
        MessageSpec(
            name="mousePosition",
            flow="observer -> server",
            payload=PayloadSpec(
                encoding="bytes", schema_ref=GLOBAL_STATE_DOC, message="MousePosition", fixed_size_bytes=6
            ),
        ),
        MessageSpec(
            name="mouseButton",
            flow="observer -> server",
            payload=PayloadSpec(
                encoding="bytes", schema_ref=GLOBAL_STATE_DOC, message="MouseButton", fixed_size_bytes=3
            ),
        ),
    ],
)

BITWORLD_EXPERIENCE = ExperienceFormatSpec(
    name="bitworld-experience",
    transport="websocket",
    description="Reward events emitted by the game server during an episode.",
    messages=[
        MessageSpec(
            name="rewardEvent",
            flow="server -> developer",
            payload=PayloadSpec(encoding="text", schema_ref=REWARD_DOC, message="RewardLine"),
            description="Newline-delimited '<name> <player> <value>' reward row.",
        ),
        MessageSpec(
            name="rewardEvent",
            flow="server -> judge",
            payload=PayloadSpec(encoding="text", schema_ref=REWARD_DOC, message="RewardLine"),
        ),
    ],
)

BITWORLD_SCORE = ScoreFormatSpec(
    name="bitworld-score-vector",
    transport="message",
    description="Judge output containing player score vectors.",
    messages=[
        MessageSpec(
            name="scoreVector",
            flow="judge -> player",
            payload=PayloadSpec(
                encoding="json",
                schema_ref=SCORE_SCHEMA,
                message="ScoreVector",
                content_type="application/json",
            ),
        ),
    ],
)

AMONG_THEM_CONFIG = ConfigSpec(
    fields=[
        ConfigFieldSpec(name="seed", type="integer"),
        ConfigFieldSpec(name="minPlayers", type="integer"),
        ConfigFieldSpec(name="maxTicks", type="integer"),
        ConfigFieldSpec(name="tasksPerPlayer", type="integer"),
        ConfigFieldSpec(name="imposterCount", type="integer"),
        ConfigFieldSpec(name="imposterCooldownTicks", type="integer"),
        ConfigFieldSpec(name="voteTimerTicks", type="integer"),
    ],
    deterministic_fields=[
        "seed",
        "minPlayers",
        "maxTicks",
        "tasksPerPlayer",
        "imposterCount",
        "imposterCooldownTicks",
        "voteTimerTicks",
    ],
)

AMONG_THEM_PACKAGE = CogamePackageSpec(
    developer=DeveloperSpec(location=LocationSpec.package("DEVELOPER.md"), name="Softmax"),
    game=GameSpec(
        name="among_them",
        title="Among Them",
        summary="A social deduction BitWorld game with crewmates, imposters, tasks, voting, and betrayal.",
        rules=LocationSpec.package("docs/bitworld.md"),
        min_players=5,
        max_players=16,
        roles=["player"],
        config=AMONG_THEM_CONFIG,
    ),
    executables=CogameExecutables(
        server=ExecutableSpec(
            artifact=LocationSpec.package("among_them/among_them.nim"),
            command=["among_them"],
            config_delivery="argv-json",
            ports=[
                ExecutablePortSpec(
                    name="wire",
                    direction="duplex",
                    format=BITSCREEN_WIRE.name,
                    endpoint="/player",
                ),
                ExecutablePortSpec(
                    name="state",
                    direction="output",
                    format=BITWORLD_STATE.name,
                    endpoint="/global",
                ),
                ExecutablePortSpec(
                    name="experience",
                    direction="output",
                    format=BITWORLD_EXPERIENCE.name,
                    endpoint="/reward",
                ),
            ],
        ),
        observer=ExecutableSpec(
            artifact=LocationSpec.package("global_client/index.html"),
            ports=[
                ExecutablePortSpec(
                    name="state",
                    direction="duplex",
                    format=BITWORLD_STATE.name,
                    endpoint="/global",
                )
            ],
        ),
        client=ExecutableSpec(
            artifact=LocationSpec.package("player_client/index.html"),
            ports=[
                ExecutablePortSpec(
                    name="wire",
                    direction="duplex",
                    format=BITSCREEN_WIRE.name,
                    endpoint="/player",
                ),
                ExecutablePortSpec(
                    name="score",
                    direction="input",
                    format=BITWORLD_SCORE.name,
                ),
            ],
        ),
        judge=ExecutableSpec(
            artifact=LocationSpec.package("softmax/judges/bitworld_reward.py"),
            ports=[
                ExecutablePortSpec(
                    name="experience",
                    direction="input",
                    format=BITWORLD_EXPERIENCE.name,
                    endpoint="/reward",
                ),
                ExecutablePortSpec(
                    name="score",
                    direction="output",
                    format=BITWORLD_SCORE.name,
                ),
            ],
        ),
    ),
    formats=CogameFormats(
        wire=BITSCREEN_WIRE,
        state=BITWORLD_STATE,
        experience=BITWORLD_EXPERIENCE,
        score=BITWORLD_SCORE,
    ),
)

AMONG_THEM_EPISODE = EpisodeGraphSpec(
    id="among-them-match-001",
    cogame_package=AMONG_THEM_PACKAGE_REF,
    config={
        "seed": 123,
        "minPlayers": 8,
        "maxTicks": 7200,
        "tasksPerPlayer": 8,
        "imposterCount": 2,
        "imposterCooldownTicks": 1200,
        "voteTimerTicks": 600,
    },
    nodes=[
        AntNodeSpec(
            id="server",
            kind="server",
            package=AMONG_THEM_PACKAGE_REF,
            executable="server",
            ports=["wire", "state", "experience"],
        ),
        AntNodeSpec(id="policy-1", kind="policy", ports=["wire", "score"]),
        AntNodeSpec(id="policy-2", kind="policy", ports=["wire", "score"]),
        AntNodeSpec(
            id="observer",
            kind="observer",
            package=AMONG_THEM_PACKAGE_REF,
            executable="observer",
            ports=["state"],
        ),
        AntNodeSpec(id="developer", kind="developer", ports=["experience"]),
        AntNodeSpec(
            id="judge",
            kind="judge",
            package=AMONG_THEM_PACKAGE_REF,
            executable="judge",
            ports=["experience", "score"],
        ),
    ],
    edges=[
        EdgeSpec(
            source=PortRef(ant="policy-1", port="wire"),
            target=PortRef(ant="server", port="wire"),
            format=BITSCREEN_WIRE.name,
        ),
        EdgeSpec(
            source=PortRef(ant="policy-2", port="wire"),
            target=PortRef(ant="server", port="wire"),
            format=BITSCREEN_WIRE.name,
        ),
        EdgeSpec(
            source=PortRef(ant="server", port="state"),
            target=PortRef(ant="observer", port="state"),
            format=BITWORLD_STATE.name,
        ),
        EdgeSpec(
            source=PortRef(ant="server", port="experience"),
            target=PortRef(ant="developer", port="experience"),
            format=BITWORLD_EXPERIENCE.name,
        ),
        EdgeSpec(
            source=PortRef(ant="server", port="experience"),
            target=PortRef(ant="judge", port="experience"),
            format=BITWORLD_EXPERIENCE.name,
        ),
        EdgeSpec(
            source=PortRef(ant="judge", port="score"),
            target=PortRef(ant="policy-1", port="score"),
            format=BITWORLD_SCORE.name,
        ),
        EdgeSpec(
            source=PortRef(ant="judge", port="score"),
            target=PortRef(ant="policy-2", port="score"),
            format=BITWORLD_SCORE.name,
        ),
    ],
)


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "cogame_package": AMONG_THEM_PACKAGE.model_dump(
                    mode="json",
                    exclude_none=True,
                ),
                "episode_graph": AMONG_THEM_EPISODE.model_dump(
                    mode="json",
                    exclude_none=True,
                ),
            },
            indent=2,
        )
    )
