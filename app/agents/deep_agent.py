import os
from deepagents import create_deep_agent
import dotenv
from client import httpxclient

dotenv.load_dotenv()
    
agent = create_deep_agent(
    model="deepseek:deepseek-flash",
    system_prompt="You are a helpful assistant.",
    tools=[httpxclient.DeepSeekClient().search, httpxclient.DeepSeekClient().fetch_url],
    memory=["./AGENTS.md"],
    skills=["./skills/"]
    )
# create_deep_agent(
#     model: str | BaseChatModel | None = None,              # 调用的底层大模型（如 "openai:gpt-5.5" 或模型实例）
#     tools: Sequence[BaseTool | Callable | dict] | None = None, # 智能体可调用的自定义工具列表
#     *,
#     system_prompt: str | SystemMessage | None = None,      # 智能体的系统提示词（核心指令与角色设定）
#     middleware: Sequence[AgentMiddleware] = (),            # 插入的额外中间件栈
#     subagents: Sequence[SubAgent | CompiledSubAgent] | None = None, # 委派任务的自定义子智能体
#     skills: list[str] | None = None,                       # 按需加载的技能目录路径
#     memory: list[str] | None = None,                       # 启动时加载的持久化长效记忆文件（如 ["./AGENTS.md"]）
#     permissions: list[FilesystemPermission] | None = None, # 文件系统的路径级访问控制权限
#     backend: BackendProtocol | None = None,                # 文件系统后端（默认使用 StateBackend）
#     interrupt_on: dict[str, bool | InterruptOnConfig] | None = None, # 工具调用前暂停以等待人工审批
#     response_format: ResponseFormat | type | dict | None = None, # 结构化输出响应格式
#     state_schema: type[DeepAgentState] | None = None,      # 自定义图状态 Schema
#     context_schema: type[ContextT] | None = None,          # 每轮运行的运行时上下文 Schema（用户ID、API Key等）
#     checkpointer: Checkpointer | None = None,              # 用于状态持久化的检查点器
#     store: BaseStore | None = None,                        # 跨线程共享的键值存储
#     debug: bool = False,                                   # 是否开启调试模式
#     name: str | None = None,                               # 智能体名称
#     cache: BaseCache | None = None                         # 缓存配置
# )
# 