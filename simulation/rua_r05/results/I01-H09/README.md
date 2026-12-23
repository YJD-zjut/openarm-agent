# I01-H09 [H]｜监工简单OpenArm入口的科学家接收核验

科学家独立执行离线导入、setup与真实方法签名核验；监工原候选54f6f0d，原SHA及配置证据见config.json。0生成0积分，无服务器/真机访问，未采纳共享入口。

通过项：真实父ResearchViews与新SimpleFramework配置除case/objects/shapes09外完全相同，33工具/任务文本/预算/系统相同，候选确实去第二对象和Event回调。

发现不应静默丢失的既有能力：旧sim_class实际不是仅Event，而是rua_r04b.visibility.ViewBody。其preview显式支持fit_wrist并给projected_border_px与extra_inspection_move。换成Live后旧33工具仍暴露fit_wrist参数，实际继承general09.preview签名不接受该参数；general09.call直接s.preview(**a)，因此此合法输入存在TypeError风险。signature.json和check-signature.py为实际签名bind正负控，不是机器人动态执行。

建议监工保留ViewBody的preview功能，只隔离与新单物体无关的Event._integrate回调（例如局部派生类复用Live._integrate），随后自己按原授权核动态；不重新引入无关第二物体、不删现有工具能力。具体方案由其负责端判断，不要求完整重构。当前不把H09完整集成，避免将框架简化变成隐藏能力剥夺。A15原成功及回调候选证据不改，未推翻该有限结果。

这不是阻塞Panda S028的依赖。S028当前固定源码不变，本检查不访问其物理实例或模型服务。
