from django.conf import settings
from django.db import models
from django.utils import timezone


class Servico(models.Model):
    nome = models.CharField(max_length=120, unique=True)
    sigla = models.CharField(max_length=3, unique=True, help_text="Letra inicial da senha, por exemplo B.")
    descricao = models.CharField("descrição", max_length=250, blank=True)
    tempo_medio_inicial = models.PositiveSmallIntegerField(
        "tempo médio inicial (min)", default=10,
        help_text="Usado para estimar a espera enquanto ainda não há atendimentos registados.",
    )
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nome"]
        verbose_name = "serviço"
        verbose_name_plural = "serviços"

    def __str__(self):
        return self.nome


class Balcao(models.Model):
    numero = models.PositiveSmallIntegerField("número", unique=True)
    funcionario = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="funcionário habitual", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="balcoes",
    )
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["numero"]
        verbose_name = "balcão"
        verbose_name_plural = "balcões"

    def __str__(self):
        return f"Balcão {self.numero}"


class Senha(models.Model):
    class Estado(models.TextChoices):
        ESPERA = "espera", "Em espera"
        CHAMADA = "chamada", "Chamada"
        ATENDIMENTO = "atendimento", "Em atendimento"
        CONCLUIDA = "concluida", "Concluída"
        AUSENTE = "ausente", "Ausente"

    class Prioridade(models.TextChoices):
        NORMAL = "normal", "Normal"
        IDOSO = "idoso", "Idoso"
        GRAVIDA = "gravida", "Grávida"
        DEFICIENCIA = "deficiencia", "Pessoa com deficiência"

    servico = models.ForeignKey(Servico, on_delete=models.PROTECT, related_name="senhas")
    dia = models.DateField(default=timezone.localdate)
    numero = models.PositiveIntegerField()
    prioridade = models.CharField(max_length=12, choices=Prioridade.choices, default=Prioridade.NORMAL)
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.ESPERA)
    criada_em = models.DateTimeField("hora de chegada", default=timezone.now)
    letra = models.CharField(
        max_length=3, blank=True, default="",
        help_text="Prefixo da senha: P nas prioritárias, a sigla do serviço nas restantes.",
    )
    prioridade_confirmada = models.BooleanField(
        default=True,
        help_text="Falso quando a prioridade foi escolhida no terminal e ainda falta o funcionário confirmar.",
    )

    class Meta:
        ordering = ["criada_em"]
        constraints = [
            models.UniqueConstraint(
                fields=["servico", "dia", "letra", "numero"], name="senha_unica_por_servico_dia_letra"
            ),
        ]
        indexes = [models.Index(fields=["dia", "estado"])]

    def __str__(self):
        return self.codigo

    @property
    def codigo(self):
        return f"{self.letra or self.servico.sigla}{self.numero:03d}"

    @property
    def prioritaria(self):
        return self.prioridade != self.Prioridade.NORMAL


class Atendimento(models.Model):
    senha = models.OneToOneField(Senha, on_delete=models.CASCADE, related_name="atendimento")
    balcao = models.ForeignKey(Balcao, on_delete=models.PROTECT, related_name="atendimentos")
    funcionario = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="atendimentos"
    )
    chamada_em = models.DateTimeField("hora de chamada", default=timezone.now)
    chamadas = models.PositiveSmallIntegerField("nº de chamadas", default=1)
    inicio_em = models.DateTimeField("início do atendimento", null=True, blank=True)
    fim_em = models.DateTimeField("conclusão", null=True, blank=True)

    class Meta:
        ordering = ["-chamada_em"]

    def __str__(self):
        return f"{self.senha} no {self.balcao}"

    @property
    def espera_minutos(self):
        """Chegada até ao início do atendimento (definição usada na metodologia)."""
        if not self.inicio_em:
            return None
        return round((self.inicio_em - self.senha.criada_em).total_seconds() / 60, 1)

    @property
    def duracao_minutos(self):
        if not (self.inicio_em and self.fim_em):
            return None
        return round((self.fim_em - self.inicio_em).total_seconds() / 60, 1)


PARAMETROS_PADRAO = {
    "janela_media_movel": (20, "Número de atendimentos usados na média móvel."),
    "alternancia": (3, "Depois de N senhas prioritárias seguidas, chama-se uma normal."),
    "aviso_a_frente": (3, "Avisa o utente por email quando faltam N pessoas à sua frente."),
    "fora_de_horario": (0, "1 = aceita pedidos de senha fora do horário (só o administrador altera)."),
    "limite_terminal": (20, "Máximo de senhas pedidas no terminal público por endereço IP em 10 minutos (0 = sem limite)."),
}


class Parametro(models.Model):
    chave = models.CharField(max_length=50, unique=True)
    valor = models.PositiveIntegerField()
    descricao = models.CharField("descrição", max_length=200, blank=True)

    class Meta:
        ordering = ["chave"]
        verbose_name = "parâmetro"

    def __str__(self):
        return f"{self.chave} = {self.valor}"


def parametro(chave):
    valor = Parametro.objects.filter(chave=chave).values_list("valor", flat=True).first()
    return valor if valor is not None else PARAMETROS_PADRAO[chave][0]


class Actividade(models.Model):
    utilizador = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    acao = models.CharField("acção", max_length=40)
    descricao = models.CharField("descrição", max_length=500, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-criado_em"]
        verbose_name_plural = "actividade"

    def __str__(self):
        return f"{self.acao}: {self.descricao}"[:80]


def registar(utilizador, acao, descricao=""):
    """Guarda uma linha no histórico (quem fez o quê e quando)."""
    if not getattr(utilizador, "is_authenticated", False):
        utilizador = None
    Actividade.objects.create(utilizador=utilizador, acao=acao[:40], descricao=descricao[:500])


TIPOS_DOCUMENTO = [
    ("certidao", "Certidão de nascimento"),
    ("cedula", "Cédula pessoal"),
    ("bi", "Bilhete de Identidade"),
    ("passaporte", "Passaporte"),
    ("outro", "Outro documento"),
]


class PerfilUtente(models.Model):
    """Conta de utente. O número do BI nunca é guardado em claro, só a versão cifrada (bi_hash)."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="perfil_utente")
    nome = models.CharField(max_length=120)
    telefone = models.CharField(max_length=20)
    bi_hash = models.CharField(max_length=64, unique=True, editable=False)
    tipo_documento = models.CharField(max_length=12, choices=TIPOS_DOCUMENTO, default="bi")
    email_confirmado = models.BooleanField(default=False)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "utente"
        verbose_name_plural = "utentes"

    def __str__(self):
        return self.nome


class SenhaRemota(models.Model):
    """Liga uma senha emitida pela conta de um utente a essa conta (serve para aplicar os limites)."""

    senha = models.OneToOneField(Senha, on_delete=models.CASCADE, related_name="remota")
    utente = models.ForeignKey(PerfilUtente, on_delete=models.CASCADE, related_name="senhas")
    criada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "senha de utente"
        verbose_name_plural = "senhas de utentes"


class PedidoPrioridade(models.Model):
    """Pedido de prioridade de um utente, validado por um funcionário no balcão. Não guarda documentos."""

    class Estado(models.TextChoices):
        PENDENTE = "pendente", "Pendente"
        VALIDADO = "validado", "Validado"
        RECUSADO = "recusado", "Recusado"

    utente = models.ForeignKey(PerfilUtente, on_delete=models.CASCADE, related_name="pedidos_prioridade")
    categoria = models.CharField(
        max_length=20,
        choices=[(v, n) for v, n in Senha.Prioridade.choices if v != Senha.Prioridade.NORMAL],
    )
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDENTE)
    pedido_em = models.DateTimeField(auto_now_add=True)
    validado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    decidido_em = models.DateTimeField(null=True, blank=True)
    valido_ate = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["-pedido_em"]
        verbose_name = "pedido de prioridade"
        verbose_name_plural = "pedidos de prioridade"
        constraints = [
            models.UniqueConstraint(
                fields=["utente"],
                condition=models.Q(estado="pendente"),
                name="um_pedido_pendente_por_utente",
            )
        ]


class AvisoEmail(models.Model):
    """Registo dos avisos enviados por email (não guarda o endereço nem o texto da mensagem)."""

    class Tipo(models.TextChoices):
        EMITIDA = "emitida", "Senha emitida"
        PROXIMA = "proxima", "Quase a ser chamado"
        CHAMADA = "chamada", "Chamada"

    class Estado(models.TextChoices):
        ENVIADO = "enviado", "Enviado"
        FALHOU = "falhou", "Falhou"

    senha = models.ForeignKey(Senha, on_delete=models.CASCADE, related_name="avisos")
    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.FALHOU)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-criado_em"]
        verbose_name = "aviso por email"
        verbose_name_plural = "avisos por email"
        constraints = [
            models.UniqueConstraint(fields=["senha", "tipo"], name="um_aviso_por_senha_e_tipo"),
        ]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.senha} · {self.get_estado_display()}"
